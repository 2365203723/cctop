"""增量解析 Claude Code 的 transcript JSONL。

每个 ~/.claude/projects/**/*.jsonl 文件记录已读字节 offset。
再次运行只读新增部分,提取 assistant 消息的 usage,按 (天, 模型) 聚合写入 store。
文件被截断/重写(mtime 变小或大小 < offset)时回退到从头读。
"""
import glob
import json
import os
from datetime import datetime


def projects_dir():
    return os.path.expanduser("~/.claude/projects")


def _parse_day(ts):
    if not ts:
        return "unknown"
    try:
        dt = datetime.fromisoformat(ts.replace("Z", "+00:00")).astimezone()
        return dt.strftime("%Y-%m-%d")
    except Exception:
        return "unknown"


def sync(store, pricing, root=None):
    """增量扫描所有 transcript,聚合写入 store。返回新处理的调用数。"""
    root = root or projects_dir()
    new_calls = 0
    for fp in glob.glob(os.path.join(root, "**", "*.jsonl"), recursive=True):
        try:
            st = os.stat(fp)
        except OSError:
            continue
        offset, _ = store.get_cursor(fp)
        # 文件被截断或重写 → 从头读(注意:已聚合的旧数据无法回滚,这是已知权衡;
        # 截断在 CC transcript 中极罕见,且 usage_daily 用 day+model 做幂等上限有限)
        if st.st_size < offset:
            offset = 0
        if offset == st.st_size:
            continue
        new_calls += _read_from(store, pricing, fp, offset)
        store.set_cursor(fp, st.st_size, st.st_mtime)
    return new_calls


def _read_from(store, pricing, fp, offset):
    count = 0
    try:
        with open(fp, "r", encoding="utf-8", errors="replace") as f:
            f.seek(offset)
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    d = json.loads(line)
                except Exception:
                    continue
                if d.get("type") != "assistant":
                    continue
                m = d.get("message", {})
                u = m.get("usage")
                if not u:
                    continue
                model = m.get("model") or "unknown"
                day = _parse_day(d.get("timestamp"))
                cost = pricing.cost(u, model)
                store.add_usage(
                    day, model,
                    u.get("input_tokens", 0) or 0,
                    u.get("output_tokens", 0) or 0,
                    u.get("cache_creation_input_tokens", 0) or 0,
                    u.get("cache_read_input_tokens", 0) or 0,
                    cost,
                )
                count += 1
    except OSError:
        pass
    return count


def summarize(store, since_day=None):
    """从 store 读聚合结果,返回 {total, by_model, by_day}。"""
    rows = store.usage_rows(since_day)
    total = {"input": 0, "output": 0, "cache_write": 0, "cache_read": 0, "cost": 0.0, "calls": 0}
    by_model = {}
    by_day = {}
    for r in rows:
        for bucket, key in ((by_model, r["model"]), (by_day, r["day"])):
            b = bucket.setdefault(key, {"input": 0, "output": 0, "cache_write": 0,
                                        "cache_read": 0, "cost": 0.0, "calls": 0})
            for k in ("input", "output", "cache_write", "cache_read", "calls"):
                b[k] += r[k]
            b["cost"] += r["cost"]
        for k in ("input", "output", "cache_write", "cache_read", "calls"):
            total[k] += r[k]
        total["cost"] += r["cost"]
    return {"total": total, "by_model": by_model, "by_day": by_day}
