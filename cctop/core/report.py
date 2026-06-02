"""报表导出 —— usage-by-day / usage-by-model / balance-history,CSV 或 JSON。

数据来自 store(增量解析后的聚合)与 balance_snapshots。
成本列已乘上配置倍率(展示口径)。
"""
import csv
import io
import json
import time

from . import transcripts
from .store import Store

KINDS = ("day", "model", "balance")
FIELDS = {
    "day": ["day", "input", "output", "cache_write", "cache_read", "calls", "cost"],
    "model": ["model", "input", "output", "cache_write", "cache_read", "calls", "cost"],
    "balance": ["site", "time", "used_usd", "remaining_usd"],
}


def collect(store, kind, multiplier=1.0, since_day=None, site=None):
    """返回 (字段列表, 行字典列表)。"""
    if kind == "balance":
        rows = []
        for r in store.all_snapshots(site):
            rows.append({
                "site": r["site"],
                "time": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(r["ts"])),
                "used_usd": round(r["used_usd"], 4) if r["used_usd"] is not None else "",
                "remaining_usd": round(r["remaining_usd"], 4) if r["remaining_usd"] is not None else "",
            })
        return FIELDS["balance"], rows

    data = transcripts.summarize(store, since_day)
    bucket = data["by_day"] if kind == "day" else data["by_model"]
    key_name = "day" if kind == "day" else "model"
    rows = []
    for k in sorted(bucket):
        v = bucket[k]
        rows.append({
            key_name: k,
            "input": v["input"], "output": v["output"],
            "cache_write": v["cache_write"], "cache_read": v["cache_read"],
            "calls": v["calls"], "cost": round(v["cost"] * multiplier, 6),
        })
    return FIELDS[kind], rows


def to_csv(fields, rows):
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=fields)
    w.writeheader()
    for r in rows:
        w.writerow(r)
    return buf.getvalue()


def to_json(fields, rows):
    return json.dumps(rows, ensure_ascii=False, indent=2)


def export(kind, fmt="csv", multiplier=1.0, since_day=None, site=None, store=None):
    own = False
    if store is None:
        store = Store()
        own = True
    try:
        fields, rows = collect(store, kind, multiplier, since_day, site)
    finally:
        if own:
            store.close()
    return to_csv(fields, rows) if fmt == "csv" else to_json(fields, rows)
