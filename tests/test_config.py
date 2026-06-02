import os
import stat

from cctop import config as cfgmod


def test_save_load_roundtrip():
    cfg = cfgmod.load()
    cfgmod.add_site(cfg, "a", "https://a", "tok-a", "newapi")
    cfgmod.save(cfg)
    again = cfgmod.load()
    assert len(again["sites"]) == 1
    assert again["sites"][0]["base_url"] == "https://a"
    # 默认阈值/价格字段齐全
    assert "thresholds" in again
    assert "pricing" in again


def test_config_file_permissions():
    cfg = cfgmod.load()
    cfgmod.add_site(cfg, "a", "https://a", "tok", "newapi")
    cfgmod.save(cfg)
    mode = stat.S_IMODE(os.stat(cfgmod.config_path()).st_mode)
    assert mode == 0o600


def test_add_site_updates_existing():
    cfg = cfgmod.load()
    cfgmod.add_site(cfg, "a", "https://a", "tok1", "newapi")
    cfgmod.add_site(cfg, "a", "https://a2", "tok2", "newapi")
    assert len(cfg["sites"]) == 1
    assert cfg["sites"][0]["base_url"] == "https://a2"


def test_remove_site():
    cfg = cfgmod.load()
    cfgmod.add_site(cfg, "a", "https://a", "tok", "newapi")
    cfgmod.add_site(cfg, "b", "https://b", "tok", "newapi")
    assert cfgmod.remove_site(cfg, "a") is True
    assert [s["name"] for s in cfg["sites"]] == ["b"]
    assert cfgmod.remove_site(cfg, "nope") is False


def test_mask_token():
    assert cfgmod.mask_token("sk-1234567890abcd").startswith("sk-123")
    assert "***" in cfgmod.mask_token("short")
    assert cfgmod.mask_token("") == ""


def test_primary_site_empty():
    cfg = cfgmod.load()
    assert cfgmod.primary_site(cfg) is None
