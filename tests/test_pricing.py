from cctop.core.pricing import Pricing


def test_opus_cost():
    p = Pricing()
    # 1M input @ $15, 1M output @ $75
    usage = {"input_tokens": 1_000_000, "output_tokens": 1_000_000}
    assert abs(p.cost(usage, "claude-opus-4-8") - 90.0) < 1e-6


def test_cache_costs():
    p = Pricing()
    usage = {"cache_creation_input_tokens": 1_000_000,
             "cache_read_input_tokens": 1_000_000}
    # opus cache_write 18.75 + cache_read 1.5
    assert abs(p.cost(usage, "claude-opus-4-8") - 20.25) < 1e-6


def test_prefix_match_sonnet():
    p = Pricing()
    usage = {"input_tokens": 1_000_000}
    assert abs(p.cost(usage, "claude-sonnet-4-6") - 3.0) < 1e-6


def test_default_for_unknown_model():
    p = Pricing()
    usage = {"input_tokens": 1_000_000}
    # 未知模型走 _default (input 3.0)
    assert abs(p.cost(usage, "some-future-model") - 3.0) < 1e-6


def test_multiplier_applies():
    p = Pricing(multiplier=0.5)
    usage = {"input_tokens": 1_000_000}
    assert abs(p.cost(usage, "claude-opus-4-8") - 7.5) < 1e-6


def test_missing_fields_default_zero():
    p = Pricing()
    assert p.cost({}, "claude-opus-4-8") == 0.0
