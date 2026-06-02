"""一次监控周期 —— 供守护进程与 CLI 复用。

tick() 做四件事:
  1. 增量 sync 本地 transcript(官方价落库)
  2. 对每个配置的中转站查余额并记快照
  3. 跑对账算有效倍率(每站独立)
  4. 按阈值评估告警(余额/日消耗/倍率)

返回结构化结果,便于 CLI 打印或 daemon 记日志。
"""
import time
from datetime import datetime

from .. import config as cfgmod
from ..adapters.registry import get_adapter
from . import alerts as alertmod
from . import reconcile as recon
from . import transcripts
from .pricing import Pricing
from .store import Store


def _today_cost(store, multiplier):
    day = datetime.now().strftime("%Y-%m-%d")
    rows = store.usage_rows(since_day=day)
    return sum(r["cost"] for r in rows) * multiplier


def tick(cfg=None, fire_alerts=True, reconcile_days=7):
    """执行一次完整监控周期。返回 dict。"""
    cfg = cfg or cfgmod.load()
    mult = cfg.get("pricing", {}).get("multiplier", 1.0)
    price_path = cfg.get("pricing", {}).get("path") or None
    thresholds = cfg.get("thresholds", {})

    store = Store()
    base_pricing = Pricing.load(price_path, multiplier=1.0)
    new_calls = transcripts.sync(store, base_pricing)
    today_cost = _today_cost(store, mult)

    balances = []
    site_reports = []
    since = time.time() - reconcile_days * 86400
    worst_ratio = None

    for site in cfg.get("sites", []):
        rep = {"name": site["name"], "ratio": None, "balance": None, "error": None}
        try:
            ad = get_adapter(site["adapter"], site["base_url"], site["token"])
            bal = ad.get_balance()
            rep["balance"] = bal
            if bal.get("used_usd") is not None:
                store.add_snapshot(site["name"], bal["used_usd"], bal.get("remaining_usd"))
            balances.append({"name": site["name"], **bal})
        except Exception as e:
            rep["error"] = str(e)
        # 对账
        try:
            res = recon.reconcile(store, since, site["name"])
            rep["ratio"] = res.get("effective_ratio")
            if rep["ratio"] is not None:
                worst_ratio = rep["ratio"] if worst_ratio is None else max(worst_ratio, rep["ratio"])
        except Exception:
            pass
        site_reports.append(rep)

    store.close()

    fired = alertmod.evaluate(
        thresholds, today_cost=today_cost, balances=balances,
        ratio=worst_ratio, fire=fire_alerts)

    return {
        "ts": time.time(),
        "new_calls": new_calls,
        "today_cost": today_cost,
        "multiplier": mult,
        "sites": site_reports,
        "alerts": [{"key": k, "title": t, "msg": m} for (k, t, m) in fired],
    }
