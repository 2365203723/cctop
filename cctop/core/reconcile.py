"""对账与倍率校准 —— cctop 的核心差异化。

思路:
  中转站在某时间窗内的「真实扣费增量」= 末快照.used_usd - 初快照.used_usd
  同期「本地官方价估算成本」    = 该时间窗内 usage_daily.cost 之和(倍率=1)
  有效倍率 effective_ratio      = relay_delta / local_cost

用途:
  - 校准:把 effective_ratio 写回 config.pricing.multiplier,让本地估算贴近真实扣费。
  - 水分检测:倍率显著高于预期(或较历史漂移)→ 告警。

注意精度:
  - 本地成本按「天」聚合,快照按秒。窗口边界用日期对齐,窗口越长越准。
  - 若本地成本为 0 或快照不足 2 个,返回 ratio=None(数据不足)。
"""
from datetime import datetime


def _ts_to_day(ts):
    try:
        return datetime.fromtimestamp(ts).strftime("%Y-%m-%d")
    except Exception:
        return None


def reconcile(store, since_ts, site_name):
    """返回对账结果 dict。"""
    snaps = store.snapshots_since(site_name, since_ts)
    snaps = [s for s in snaps if s["used_usd"] is not None]
    result = {
        "site": site_name,
        "snapshots": len(snaps),
        "relay_delta_usd": None,
        "local_cost_usd": None,
        "effective_ratio": None,
        "window_start_day": None,
        "window_end_day": None,
        "note": "",
    }
    if len(snaps) < 2:
        result["note"] = "快照不足 2 个,无法对账。多记几次 balance 快照后再试。"
        return result

    first, last = snaps[0], snaps[-1]
    relay_delta = last["used_usd"] - first["used_usd"]
    start_day = _ts_to_day(first["ts"])
    end_day = _ts_to_day(last["ts"])
    result["window_start_day"] = start_day
    result["window_end_day"] = end_day
    result["relay_delta_usd"] = relay_delta

    # 同期本地官方价成本: 取 [start_day, end_day] 范围内的 usage_daily
    rows = store.usage_rows(since_day=start_day)
    local_cost = 0.0
    for r in rows:
        if end_day is None or r["day"] <= end_day:
            local_cost += r["cost"]
    result["local_cost_usd"] = local_cost

    if local_cost > 0 and relay_delta >= 0:
        result["effective_ratio"] = relay_delta / local_cost
    else:
        result["note"] = ("本地成本为 0 或中转站增量异常(可能快照期间未用 CC,"
                          "或 used_usd 单位与预期不符)。")
    return result


def check_anomalies(ratio, thresholds):
    """对账结果做阈值检查,返回告警字符串列表。"""
    alerts = []
    if ratio is None:
        return alerts
    limit = thresholds.get("ratio_alert", 1.5)
    if ratio > limit:
        alerts.append(
            "有效倍率 %.2fx 超过阈值 %.2fx — 中转站扣费高于本地估算,留意是否被加价。"
            % (ratio, limit))
    return alerts
