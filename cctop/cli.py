"""cctop CLI。

子命令:
  init        探测中转站、写入 config(可从环境变量 ANTHROPIC_BASE_URL/AUTH_TOKEN 引导)
  sync        增量解析本地 transcript 入库
  today       今日 token 汇总
  status      单行摘要(--plain 给菜单栏插件)
  balance     查中转站余额并记快照(--log)
  reconcile   对账,算有效倍率
  serve       起 Web 仪表盘
"""
import argparse
import json
import os
import sys
import time

from . import config as cfgmod
from .adapters.registry import detect_adapter, get_adapter
from .core import reconcile as recon
from .core import transcripts
from .core.pricing import Pricing
from .core.store import Store


def _pricing(cfg, multiplier=None):
    p = cfg.get("pricing", {})
    mult = multiplier if multiplier is not None else p.get("multiplier", 1.0)
    return Pricing.load(p.get("path") or None, multiplier=mult)


def cmd_init(args):
    cfg = cfgmod.load()
    base = args.base_url or os.environ.get("ANTHROPIC_BASE_URL", "")
    token = args.token or os.environ.get("ANTHROPIC_AUTH_TOKEN", "")
    name = args.name or "default"
    if not base or not token:
        print("缺少 base_url/token。用 --base-url/--token 或设 ANTHROPIC_BASE_URL/ANTHROPIC_AUTH_TOKEN。")
        return 1
    print("探测中转站内核 ...")
    adapter_name, ad = detect_adapter(base, token)
    if not adapter_name:
        print("未能识别内核,默认按 newapi 处理。")
        adapter_name = "newapi"
    else:
        print("识别为: %s" % adapter_name)
    cfgmod.add_site(cfg, name, base, token, adapter_name)
    cfgmod.save(cfg)
    print("已写入 %s" % cfgmod.config_path())
    return 0


def cmd_sync(args):
    cfg = cfgmod.load()
    s = Store()
    n = transcripts.sync(s, _pricing(cfg, multiplier=1.0))  # 官方价落库
    s.close()
    print("同步完成,新处理 %d 次调用。" % n)
    return 0


def _summary(days=0):
    cfg = cfgmod.load()
    s = Store()
    transcripts.sync(s, _pricing(cfg, multiplier=1.0))
    since = None
    if days:
        from datetime import datetime, timedelta
        since = (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d")
    data = transcripts.summarize(s, since)
    s.close()
    mult = cfg.get("pricing", {}).get("multiplier", 1.0)
    return data, mult


def cmd_today(args):
    data, mult = _summary(days=1)
    t = data["total"]
    print("\n  今日 Claude Code 消耗 (调用 %d 次)\n" % t["calls"])
    print("  %-22s %12s %12s %10s" % ("模型", "输入", "输出", "成本$"))
    print("  " + "-" * 60)
    for m, v in sorted(data["by_model"].items(), key=lambda x: -x[1]["cost"]):
        print("  %-22s %12s %12s %10.4f" % (
            m.replace("claude-", "")[:22], f"{v['input']:,}", f"{v['output']:,}", v["cost"] * mult))
    print("  " + "-" * 60)
    print("  %-22s %12s %12s %10.4f\n" % (
        "TOTAL", f"{t['input']:,}", f"{t['output']:,}", t["cost"] * mult))
    return 0


def _balance(cfg, site, log=False):
    ad = get_adapter(site["adapter"], site["base_url"], site["token"])
    bal = ad.get_balance()
    if log and bal.get("used_usd") is not None:
        s = Store()
        s.add_snapshot(site["name"], bal["used_usd"], bal.get("remaining_usd"))
        s.close()
    return bal


def _select_sites(cfg, name=None):
    """返回要操作的站点列表。name 指定单站,否则全部。"""
    sites = cfg.get("sites", [])
    if name:
        return [s for s in sites if s.get("name") == name]
    return sites


def _print_balance(site, bal):
    print("\n  中转站: %s (%s)" % (site["name"], site["base_url"]))
    print("  累计已消耗: %s" % ("$%.4f" % bal["used_usd"] if bal.get("used_usd") is not None else "查询失败"))
    if bal.get("remaining_usd") is not None:
        print("  剩余:       $%.4f" % bal["remaining_usd"])
    else:
        print("  剩余:       未设硬限额(或需后台系统令牌查精确余额)")


def cmd_balance(args):
    cfg = cfgmod.load()
    sites = _select_sites(cfg, getattr(args, "site", None))
    if not sites:
        print("未配置中转站(或 --site 名称不存在),先运行 cctop init。")
        return 1
    for site in sites:
        try:
            bal = _balance(cfg, site, log=args.log)
            _print_balance(site, bal)
        except Exception as e:
            print("\n  中转站: %s — 查询失败: %s" % (site["name"], e))
    print()
    return 0


def cmd_reconcile(args):
    cfg = cfgmod.load()
    sites = _select_sites(cfg, getattr(args, "site", None))
    if not sites:
        print("未配置中转站,先运行 cctop init。")
        return 1
    rc = 0
    for site in sites:
        rc = _reconcile_one(cfg, site, args) or rc
    return rc


def _reconcile_one(cfg, site, args):
    # 先记一笔当前快照,保证有末端点
    try:
        _balance(cfg, site, log=True)
    except Exception:
        pass
    s = Store()
    transcripts.sync(s, _pricing(cfg, multiplier=1.0))
    res = recon.reconcile(s, time.time() - args.days * 86400, site["name"])
    s.close()
    print("\n  [%s] 对账窗口: %s → %s (最近 %d 天)" % (
        site["name"], res.get("window_start_day"), res.get("window_end_day"), args.days))
    if res.get("effective_ratio") is not None:
        print("  中转站实扣增量: $%.4f" % res["relay_delta_usd"])
        print("  本地官方价估算: $%.4f" % res["local_cost_usd"])
        print("  有效倍率:       %.3fx" % res["effective_ratio"])
        for a in recon.check_anomalies(res["effective_ratio"], cfg.get("thresholds", {})):
            print("  ⚠ " + a)
        if args.calibrate:
            cfg.setdefault("pricing", {})["multiplier"] = round(res["effective_ratio"], 4)
            cfgmod.save(cfg)
            print("  已将倍率 %.4f 写入配置。" % res["effective_ratio"])
    else:
        print("  " + (res.get("note") or "数据不足"))
    print()
    return 0


def cmd_status(args):
    data, mult = _summary(days=1)
    t = data["total"]
    cost = t["cost"] * mult
    cfg = cfgmod.load()

    if getattr(args, "json", False):
        sites = []
        for site in cfg.get("sites", []):
            try:
                bal = _balance(cfg, site)
            except Exception as e:
                bal = {"error": str(e)}
            sites.append({"name": site["name"], "base_url": site.get("base_url"), **bal})
        print(json.dumps({
            "today_cost": cost, "today_calls": t["calls"],
            "multiplier": mult, "sites": sites,
        }, ensure_ascii=False))
        return 0

    used = None
    site = cfgmod.primary_site(cfg)
    if site:
        try:
            used = _balance(cfg, site).get("used_usd")
        except Exception:
            used = None
    if args.plain:
        # 给菜单栏: 今日$ · 累计$
        seg = "CC $%.2f" % cost
        if used is not None:
            seg += " · 站$%.1f" % used
        print(seg)
    else:
        print("今日 %d 次调用 · 估算 $%.4f%s" % (
            t["calls"], cost, ("" if used is None else " · 中转站累计 $%.2f" % used)))
    return 0


def cmd_watch(args):
    from .core import daemon
    action = getattr(args, "action", "run")
    if action == "run":
        daemon.run_loop(args.interval)
        return 0
    if action == "start":
        return daemon.start(args.interval)
    if action == "stop":
        return daemon.stop()
    if action == "status":
        return daemon.status()
    return 1


def cmd_sites(args):
    cfg = cfgmod.load()
    action = getattr(args, "action", "list")
    if action == "remove":
        if not args.name:
            print("用 --name 指定要删除的站点。")
            return 1
        if cfgmod.remove_site(cfg, args.name):
            cfgmod.save(cfg)
            print("已删除站点: %s" % args.name)
            return 0
        print("未找到站点: %s" % args.name)
        return 1
    # list
    sites = cfg.get("sites", [])
    if not sites:
        print("未配置中转站,先运行 cctop init。")
        return 0
    print("\n  已配置中转站 (%d):\n" % len(sites))
    print("  %-12s %-30s %-10s %s" % ("名称", "地址", "内核", "令牌"))
    print("  " + "-" * 70)
    for s in sites:
        print("  %-12s %-30s %-10s %s" % (
            s.get("name", "")[:12], s.get("base_url", "")[:30],
            s.get("adapter", ""), cfgmod.mask_token(s.get("token", ""))))
    print()
    return 0


def cmd_export(args):
    from datetime import datetime, timedelta

    from .core import report
    cfg = cfgmod.load()
    mult = cfg.get("pricing", {}).get("multiplier", 1.0)
    since = None
    if args.days:
        since = (datetime.now() - timedelta(days=args.days)).strftime("%Y-%m-%d")
    # 导出前先同步,保证数据最新(balance 历史不需要)
    if args.kind != "balance":
        s = Store()
        transcripts.sync(s, _pricing(cfg, multiplier=1.0))
        s.close()
    out = report.export(args.kind, fmt=args.format, multiplier=mult,
                        since_day=since, site=getattr(args, "site", None))
    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            f.write(out)
        print("已导出 %s (%s) → %s" % (args.kind, args.format, args.out))
    else:
        sys.stdout.write(out)
        if not out.endswith("\n"):
            sys.stdout.write("\n")
    return 0


def cmd_serve(args):
    import uvicorn

    from .server.app import create_app
    app = create_app()
    print("仪表盘: http://%s:%d" % (args.host, args.port))
    uvicorn.run(app, host=args.host, port=args.port, log_level="warning")
    return 0


def main(argv=None):
    p = argparse.ArgumentParser(prog="cctop", description="Claude Code 消耗 & 中转站对账")
    sub = p.add_subparsers(dest="cmd")

    pi = sub.add_parser("init")
    pi.add_argument("--base-url")
    pi.add_argument("--token")
    pi.add_argument("--name")
    pi.set_defaults(fn=cmd_init)
    sub.add_parser("sync").set_defaults(fn=cmd_sync)
    sub.add_parser("today").set_defaults(fn=cmd_today)
    pb = sub.add_parser("balance")
    pb.add_argument("--log", action="store_true")
    pb.add_argument("--site")
    pb.set_defaults(fn=cmd_balance)
    pr = sub.add_parser("reconcile")
    pr.add_argument("--days", type=int, default=7)
    pr.add_argument("--calibrate", action="store_true")
    pr.add_argument("--site")
    pr.set_defaults(fn=cmd_reconcile)
    ps = sub.add_parser("status")
    ps.add_argument("--plain", action="store_true")
    ps.add_argument("--json", action="store_true")
    ps.set_defaults(fn=cmd_status)
    pv = sub.add_parser("serve")
    pv.add_argument("--host", default="127.0.0.1")
    pv.add_argument("--port", type=int, default=8787)
    pv.set_defaults(fn=cmd_serve)
    pw = sub.add_parser("watch", help="后台轮询守护进程")
    pw.add_argument("action", nargs="?", default="run",
                    choices=["run", "start", "stop", "status"])
    pw.add_argument("--interval", type=int, default=600, help="轮询间隔秒,默认 600")
    pw.set_defaults(fn=cmd_watch)
    pe = sub.add_parser("export", help="导出报表 CSV/JSON")
    pe.add_argument("kind", choices=["day", "model", "balance"])
    pe.add_argument("--format", choices=["csv", "json"], default="csv")
    pe.add_argument("--out", help="输出文件,缺省打到 stdout")
    pe.add_argument("--days", type=int, help="仅最近 N 天(day/model)")
    pe.add_argument("--site", help="仅某站(balance)")
    pe.set_defaults(fn=cmd_export)
    px = sub.add_parser("sites", help="管理已配置中转站")
    px.add_argument("action", nargs="?", default="list", choices=["list", "remove"])
    px.add_argument("--name")
    px.set_defaults(fn=cmd_sites)

    args = p.parse_args(argv)
    if not getattr(args, "fn", None):
        p.print_help()
        return 0
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
