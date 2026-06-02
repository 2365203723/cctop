import time

from cctop.core import report


def test_export_model_csv(store):
    day = time.strftime("%Y-%m-%d")
    store.add_usage(day, "claude-opus-4-8", 100, 50, 0, 0, cost=1.0)
    out = report.export("model", fmt="csv", store=store)
    assert "model,input,output" in out
    assert "claude-opus-4-8" in out


def test_export_balance_json(store):
    store.add_snapshot("s1", 12.5, 7.5)
    out = report.export("balance", fmt="json", store=store)
    assert '"site"' in out
    assert "12.5" in out


def test_multiplier_applied_to_cost(store):
    day = time.strftime("%Y-%m-%d")
    store.add_usage(day, "claude-opus-4-8", 0, 0, 0, 0, cost=10.0)
    fields, rows = report.collect(store, "model", multiplier=0.5)
    assert rows[0]["cost"] == 5.0
