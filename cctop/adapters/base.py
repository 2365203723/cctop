"""适配器接口。

每个中转站内核(new-api / one-api / ...)实现一个 Adapter。
约定返回:
  get_usage()   -> {"used_usd": float|None}   累计已消耗(美元)
  get_balance() -> {"hard_limit_usd": float|None, "remaining_usd": float|None}
单位换算在适配器内部完成,对外统一为美元。
"""


class Adapter:
    name = "base"

    def __init__(self, base_url, token, timeout=10.0):
        self.base_url = base_url.rstrip("/")
        self.token = token
        self.timeout = timeout

    @classmethod
    def detect(cls, base_url, token, timeout=8.0):
        """探测该 base_url 是否属于本适配器。返回 bool。子类覆盖。"""
        return False

    def get_usage(self):
        raise NotImplementedError

    def get_balance(self):
        raise NotImplementedError
