import json

from cctop.core import transcripts
from cctop.core.pricing import Pricing


def _write_jsonl(path, records):
    with open(path, "w", encoding="utf-8") as f:
        for r in records:
            f.write(json.dumps(r) + "\n")


def _assistant(ts, model, usage):
    return {"type": "assistant", "timestamp": ts,
            "message": {"model": model, "usage": usage}}


def test_sync_and_summarize(tmp_path, store):
    root = tmp_path / "projects" / "p1"
    root.mkdir(parents=True)
    fp = root / "sess.jsonl"
    _write_jsonl(fp, [
        {"type": "user", "message": {}},  # 非 assistant,跳过
        _assistant("2026-06-02T10:00:00Z", "claude-opus-4-8",
                   {"input_tokens": 1000, "output_tokens": 500}),
        _assistant("2026-06-02T11:00:00Z", "claude-sonnet-4-6",
                   {"input_tokens": 2000, "output_tokens": 0}),
    ])
    pricing = Pricing(multiplier=1.0)
    n = transcripts.sync(store, pricing, root=str(tmp_path / "projects"))
    assert n == 2

    data = transcripts.summarize(store)
    assert data["total"]["calls"] == 2
    assert data["total"]["input"] == 3000
    assert data["total"]["output"] == 500
    assert "claude-opus-4-8" in data["by_model"]
    assert "2026-06-02" in data["by_day"]


def test_incremental_no_double_count(tmp_path, store):
    root = tmp_path / "projects"
    (root / "p").mkdir(parents=True)
    fp = root / "p" / "s.jsonl"
    _write_jsonl(fp, [_assistant("2026-06-02T10:00:00Z", "claude-opus-4-8",
                                 {"input_tokens": 1000})])
    pricing = Pricing()
    assert transcripts.sync(store, pricing, root=str(root)) == 1
    # 再次 sync,无新增行 → 0
    assert transcripts.sync(store, pricing, root=str(root)) == 0

    # 追加一行 → 只处理新增的 1 条
    with open(fp, "a", encoding="utf-8") as f:
        f.write(json.dumps(_assistant("2026-06-02T12:00:00Z", "claude-opus-4-8",
                                      {"input_tokens": 500})) + "\n")
    assert transcripts.sync(store, pricing, root=str(root)) == 1

    data = transcripts.summarize(store)
    assert data["total"]["calls"] == 2
    assert data["total"]["input"] == 1500
