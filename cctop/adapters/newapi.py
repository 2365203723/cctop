"""new-api / one-api 内核适配器(cctq.ai 即此类)。

要点:
  - 部分站点用 WAF 拦截非浏览器/非 curl 的 User-Agent,故固定带 curl UA。
  - billing 接口:
      GET /v1/dashboard/billing/usage         -> {"total_usage": <已消耗>}
      GET /v1/dashboard/billing/subscription  -> {"hard_limit_usd": <上限>}
  - total_usage 单位在不同站存在歧义(美元 / 美分*? / 额度点)。
    实测 cctq 返回的是「美元×?」——经两快照与本地 token 比对,按美元处理最贴近。
    若 hard_limit_usd 是占位大数(>=1e8),视为「未设硬限额」。
  - 精确账户余额(/api/user/self)需要后台「系统访问令牌」,普通 sk- key 无权限,
    故 remaining 仅在有合理 hard_limit 时由 limit-used 推出。
"""
import httpx

from .base import Adapter

UA = "curl/8.0"
PLACEHOLDER_LIMIT = 1e8  # >= 此值视为未设硬限额


class NewApiAdapter(Adapter):
    name = "newapi"

    def _get(self, path):
        headers = {"Authorization": "Bearer " + self.token, "User-Agent": UA}
        with httpx.Client(timeout=self.timeout, follow_redirects=True) as c:
            r = c.get(self.base_url + path, headers=headers)
            r.raise_for_status()
            return r.json()

    @classmethod
    def detect(cls, base_url, token, timeout=8.0):
        a = cls(base_url, token, timeout)
        try:
            data = a._get("/v1/dashboard/billing/usage")
            return "total_usage" in data
        except Exception:
            return False

    def get_usage(self):
        try:
            data = self._get("/v1/dashboard/billing/usage")
            used = data.get("total_usage")
            return {"used_usd": float(used) if used is not None else None}
        except Exception:
            return {"used_usd": None}

    def get_balance(self):
        used = self.get_usage().get("used_usd")
        limit = None
        try:
            sub = self._get("/v1/dashboard/billing/subscription")
            limit = sub.get("hard_limit_usd")
        except Exception:
            limit = None
        remaining = None
        if (limit is not None and limit < PLACEHOLDER_LIMIT and used is not None):
            remaining = limit - used
        return {
            "hard_limit_usd": limit if (limit is not None and limit < PLACEHOLDER_LIMIT) else None,
            "remaining_usd": remaining,
            "used_usd": used,
        }
