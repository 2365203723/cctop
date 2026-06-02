import time

from cctop.core import reconcile


def test_ratio_basic(store):
    # 两个快照: used 从 10 → 20,relay_delta = 10
    now = time.time()
    store.add_snapshot("s1", 10.0, ts=now - 100)
    store.add_snapshot("s1", 20.0, ts=now)
    # 本地官方价成本 = 20(同窗口)→ ratio = 10/20 = 0.5
    day = time.strftime("%Y-%m-%d", time.localtime(now))
    store.add_usage(day, "claude-opus-4-8", 0, 0, 0, 0, cost=20.0)

    res = reconcile.reconcile(store, now - 200, "s1")
    assert res["relay_delta_usd"] == 10.0
    assert abs(res["local_cost_usd"] - 20.0) < 1e-9
    assert abs(res["effective_ratio"] - 0.5) < 1e-9


def test_insufficient_snapshots(store):
    now = time.time()
    store.add_snapshot("s1", 10.0, ts=now)
    res = reconcile.reconcile(store, now - 200, "s1")
    assert res["effective_ratio"] is None
    assert res["snapshots"] == 1


def test_anomaly_alert():
    alerts = reconcile.check_anomalies(2.0, {"ratio_alert": 1.5})
    assert len(alerts) == 1
    assert reconcile.check_anomalies(1.0, {"ratio_alert": 1.5}) == []
    assert reconcile.check_anomalies(None, {"ratio_alert": 1.5}) == []
