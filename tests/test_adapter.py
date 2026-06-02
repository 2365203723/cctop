from cctop.adapters.newapi import NewApiAdapter


def test_balance_with_real_limit(monkeypatch):
    ad = NewApiAdapter("https://x", "tok")
    responses = {
        "/v1/dashboard/billing/usage": {"total_usage": 30.0},
        "/v1/dashboard/billing/subscription": {"hard_limit_usd": 100.0},
    }
    monkeypatch.setattr(ad, "_get", lambda path: responses[path])
    bal = ad.get_balance()
    assert bal["used_usd"] == 30.0
    assert bal["hard_limit_usd"] == 100.0
    assert abs(bal["remaining_usd"] - 70.0) < 1e-9


def test_placeholder_limit_means_no_cap(monkeypatch):
    ad = NewApiAdapter("https://x", "tok")
    responses = {
        "/v1/dashboard/billing/usage": {"total_usage": 30.0},
        "/v1/dashboard/billing/subscription": {"hard_limit_usd": 1e8},  # 占位
    }
    monkeypatch.setattr(ad, "_get", lambda path: responses[path])
    bal = ad.get_balance()
    assert bal["used_usd"] == 30.0
    assert bal["hard_limit_usd"] is None
    assert bal["remaining_usd"] is None


def test_usage_query_failure(monkeypatch):
    ad = NewApiAdapter("https://x", "tok")

    def boom(path):
        raise RuntimeError("network")
    monkeypatch.setattr(ad, "_get", boom)
    assert ad.get_usage()["used_usd"] is None
