"""配置管理。

~/.config/cctop/config.toml,结构:

  [[sites]]
  name = "cctq"
  base_url = "https://..."
  token = "sk-..."
  adapter = "newapi"     # 自动探测写入

  [thresholds]
  min_remaining_usd = 5.0
  max_daily_usd = 20.0
  ratio_alert = 1.5       # 有效倍率超过此值告警

  [pricing]
  path = ""               # 可选: 自定义价格表 json
  multiplier = 1.0        # 中转站倍率(展示层用)

token 为敏感数据,配置文件权限收紧到 0600。
"""
import copy
import os
import sys

if sys.version_info >= (3, 11):
    import tomllib as _toml_r

    def _loads(s):
        return _toml_r.loads(s)
else:
    import tomli as _toml_r

    def _loads(s):
        return _toml_r.loads(s)

import tomli_w


def config_dir():
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
    d = os.path.join(base, "cctop")
    os.makedirs(d, exist_ok=True)
    return d


def config_path():
    return os.path.join(config_dir(), "config.toml")


DEFAULTS = {
    "sites": [],
    "thresholds": {"min_remaining_usd": 5.0, "max_daily_usd": 20.0, "ratio_alert": 1.5},
    "pricing": {"path": "", "multiplier": 1.0},
}


def load():
    path = config_path()
    # 深拷贝默认值,避免返回的可变结构(sites 列表等)与模块级 DEFAULTS 共享对象
    if not os.path.exists(path):
        return copy.deepcopy(DEFAULTS)
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = _loads(f.read())
    except Exception:
        return copy.deepcopy(DEFAULTS)
    # 合并默认,保证字段齐全
    out = copy.deepcopy(DEFAULTS)
    out.update(data)
    for k in ("thresholds", "pricing"):
        merged = dict(DEFAULTS[k])
        merged.update(out.get(k, {}))
        out[k] = merged
    out.setdefault("sites", [])
    return out


def save(cfg):
    path = config_path()
    # 先写临时文件再 rename,避免中途崩溃留下半截配置
    tmp = path + ".tmp"
    with open(tmp, "wb") as f:
        f.write(tomli_w.dumps(cfg).encode("utf-8"))
    os.replace(tmp, path)
    try:
        os.chmod(path, 0o600)  # 含 token,收紧权限
    except OSError:
        pass


def add_site(cfg, name, base_url, token, adapter):
    sites = cfg.setdefault("sites", [])
    for s in sites:
        if s.get("name") == name:
            s.update({"base_url": base_url, "token": token, "adapter": adapter})
            return cfg
    sites.append({"name": name, "base_url": base_url, "token": token, "adapter": adapter})
    return cfg


def primary_site(cfg):
    sites = cfg.get("sites") or []
    return sites[0] if sites else None


def remove_site(cfg, name):
    """按名字删除站点。返回是否删除了任何站。"""
    sites = cfg.get("sites") or []
    before = len(sites)
    cfg["sites"] = [s for s in sites if s.get("name") != name]
    return len(cfg["sites"]) < before


def mask_token(token):
    """token 脱敏:保留前后少量字符。"""
    if not token:
        return ""
    if len(token) <= 10:
        return token[:3] + "***"
    return token[:6] + "***" + token[-4:]
