"""共享 fixtures —— 把 XDG 目录指向临时路径,隔离真实配置与数据库。"""

import pytest


@pytest.fixture(autouse=True)
def isolated_env(tmp_path, monkeypatch):
    """每个测试用独立的 config/data 目录,避免污染用户环境。"""
    cfg = tmp_path / "config"
    data = tmp_path / "data"
    cfg.mkdir()
    data.mkdir()
    monkeypatch.setenv("XDG_CONFIG_HOME", str(cfg))
    monkeypatch.setenv("XDG_DATA_HOME", str(data))
    # 清掉可能影响 init 的真实凭据
    monkeypatch.delenv("ANTHROPIC_BASE_URL", raising=False)
    monkeypatch.delenv("ANTHROPIC_AUTH_TOKEN", raising=False)
    yield tmp_path


@pytest.fixture
def store(tmp_path):
    from cctop.core.store import Store
    s = Store(path=str(tmp_path / "test.db"))
    yield s
    s.close()
