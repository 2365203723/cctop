"""适配器注册与自动探测。

按已注册适配器逐个 detect,返回第一个匹配的。
新增中转站内核只需在此注册。
"""
from .newapi import NewApiAdapter

ADAPTERS = [NewApiAdapter]
_BY_NAME = {a.name: a for a in ADAPTERS}


def get_adapter(name, base_url, token, timeout=10.0):
    """按名字实例化适配器。"""
    cls = _BY_NAME.get(name)
    if cls is None:
        raise ValueError("unknown adapter: %s" % name)
    return cls(base_url, token, timeout)


def detect_adapter(base_url, token, timeout=8.0):
    """自动探测 base_url 属于哪个内核。返回 (name, adapter) 或 (None, None)。"""
    for cls in ADAPTERS:
        try:
            if cls.detect(base_url, token, timeout):
                return cls.name, cls(base_url, token, timeout)
        except Exception:
            continue
    return None, None
