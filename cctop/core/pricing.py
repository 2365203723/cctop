"""价格表与成本计算。

价格单位: 美元 / 百万 token。按 jsonl 里的 message.model 前缀匹配。
内置官方价;用户可通过 config 覆盖,或整体乘以中转站倍率。
"""
import json
import os

# 默认官方价 (USD per 1M tokens)
DEFAULT_PRICES = {
    "claude-opus":   {"input": 15.0, "output": 75.0, "cache_write": 18.75, "cache_read": 1.5},
    "claude-sonnet": {"input": 3.0,  "output": 15.0, "cache_write": 3.75,  "cache_read": 0.3},
    "claude-haiku":  {"input": 1.0,  "output": 5.0,  "cache_write": 1.25,  "cache_read": 0.1},
    "_default":      {"input": 3.0,  "output": 15.0, "cache_write": 3.75,  "cache_read": 0.3},
}


class Pricing:
    """成本计算器。可加载用户价格表,并整体应用一个中转站倍率。"""

    def __init__(self, prices=None, multiplier=1.0):
        self.prices = prices or dict(DEFAULT_PRICES)
        self.multiplier = multiplier

    @classmethod
    def load(cls, path=None, multiplier=1.0):
        """从 JSON 文件加载价格表;缺失则用内置默认。忽略 _comment 等下划线键(除 _default)。"""
        prices = dict(DEFAULT_PRICES)
        if path and os.path.exists(path):
            try:
                with open(path) as f:
                    raw = json.load(f)
                for k, v in raw.items():
                    if k.startswith("_") and k != "_default":
                        continue
                    if isinstance(v, dict):
                        prices[k] = v
            except Exception:
                pass
        return cls(prices, multiplier)

    def _rate(self, model):
        if model:
            for key, p in self.prices.items():
                if key != "_default" and model.startswith(key):
                    return p
        return self.prices.get("_default", DEFAULT_PRICES["_default"])

    def cost(self, usage, model):
        """给定一条 usage dict 与模型名,返回估算美元成本(已含倍率)。"""
        p = self._rate(model)
        inp = usage.get("input_tokens", 0) or 0
        out = usage.get("output_tokens", 0) or 0
        cw = usage.get("cache_creation_input_tokens", 0) or 0
        cr = usage.get("cache_read_input_tokens", 0) or 0
        raw = (inp * p["input"] + out * p["output"]
               + cw * p["cache_write"] + cr * p["cache_read"]) / 1_000_000
        return raw * self.multiplier
