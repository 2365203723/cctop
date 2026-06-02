"""FastAPI 服务 + 静态仪表盘。

接口:
  GET /api/summary?days=N   token 汇总(total/by_model/by_day,含倍率后成本)
  GET /api/trend?days=N     按天趋势(token + cost)
  GET /api/balance          各中转站最新快照
  GET /api/reconcile?days=N 对账(有效倍率)
  GET /                     静态仪表盘
启动前会先 sync 一次本地 transcript。
"""
import os
import time
from datetime import datetime, timedelta

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .. import config as cfgmod
from ..adapters.registry import get_adapter
from ..core import reconcile as recon
from ..core import transcripts
from ..core.pricing import Pricing
from ..core.store import Store

STATIC = os.path.join(os.path.dirname(__file__), "static")


def _since_day(days):
    if not days:
        return None
    return (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d")


def create_app():
    app = FastAPI(title="cctop", version="0.1.0")
    cfg = cfgmod.load()
    multiplier = cfg.get("pricing", {}).get("multiplier", 1.0)
    price_path = cfg.get("pricing", {}).get("path") or None

    def open_store():
        return Store()

    # 启动时增量同步(官方价,倍率=1 落库;展示层再乘 multiplier)
    base_pricing = Pricing.load(price_path, multiplier=1.0)
    s = open_store()
    transcripts.sync(s, base_pricing)
    s.close()

    @app.get("/api/summary")
    def summary(days: int = 0):
        s = open_store()
        data = transcripts.summarize(s, _since_day(days))
        s.close()
        # 应用倍率到成本(展示口径)
        for bucket in ("by_model", "by_day"):
            for v in data[bucket].values():
                v["cost"] *= multiplier
        data["total"]["cost"] *= multiplier
        data["multiplier"] = multiplier
        return data

    @app.get("/api/trend")
    def trend(days: int = 30):
        s = open_store()
        data = transcripts.summarize(s, _since_day(days))
        s.close()
        days_sorted = sorted(data["by_day"].keys())
        series = []
        for d in days_sorted:
            v = data["by_day"][d]
            tokens = v["input"] + v["output"] + v["cache_write"] + v["cache_read"]
            series.append({"day": d, "tokens": tokens, "cost": v["cost"] * multiplier})
        return {"series": series}

    @app.get("/api/balance")
    def balance():
        out = []
        for site in cfg.get("sites", []):
            try:
                ad = get_adapter(site["adapter"], site["base_url"], site["token"])
                bal = ad.get_balance()
            except Exception as e:
                bal = {"error": str(e)}
            out.append({"name": site["name"], **bal})
        return {"sites": out}

    @app.get("/api/reconcile")
    def reconcile_ep(days: int = 7):
        s = open_store()
        site = cfgmod.primary_site(cfg)
        if not site:
            s.close()
            return {"error": "no site configured"}
        since = time.time() - days * 86400
        res = recon.reconcile(s, since, site["name"])
        s.close()
        res["alerts"] = recon.check_anomalies(
            res.get("effective_ratio"), cfg.get("thresholds", {}))
        return res

    @app.get("/")
    def index():
        return FileResponse(os.path.join(STATIC, "index.html"))

    if os.path.isdir(STATIC):
        app.mount("/static", StaticFiles(directory=STATIC), name="static")
    return app
