"""FastAPI 接口契约（可选依赖，仅定义契约，不影响核心引擎零依赖运行）。

安装：pip install fastapi uvicorn pydantic
启动：uvicorn vpp.api:app --reload
"""

try:
    from fastapi import FastAPI, HTTPException
    from pydantic import BaseModel
    from typing import List
except ImportError:  # 允许无 FastAPI 环境下导入而不报错
    FastAPI = None

from .config import load_rules
from .engine import run_check
from .clearing import run_clearing
from .models import Bid
from datetime import datetime

RULES_PATH = "configs/chongqing_2025.json"
LOAD_CSV = "data/sample_load.csv"

if FastAPI is not None:
    app = FastAPI(title="中国式需求响应合规算法引擎", version="0.1.0")

    class CheckRequest(BaseModel):
        event_json_path: str
        rules_path: str = RULES_PATH
        load_csv_path: str = LOAD_CSV

    class BidIn(BaseModel):
        bid_id: str
        price: float
        capacity_kw: float
        submit_time: str
        bid_type: str = "load"

    class ClearRequest(BaseModel):
        bids: List[BidIn]
        demand_kw: float
        rules_path: str = RULES_PATH

    @app.get("/health")
    def health():
        return {"status": "ok", "disclaimer": "研究/自检用途，不参与市场交易"}

    @app.post("/v1/check")
    def check(req: CheckRequest):
        try:
            return run_check(req.load_csv_path, req.event_json_path, req.rules_path)
        except (FileNotFoundError, ValueError) as e:
            raise HTTPException(status_code=400, detail=str(e))

    @app.post("/v1/clearing")
    def clearing(req: ClearRequest):
        cfg = load_rules(req.rules_path)
        bids = [
            Bid(
                bid_id=b.bid_id,
                price=b.price,
                capacity_kw=b.capacity_kw,
                submit_time=datetime.strptime(b.submit_time, "%Y-%m-%d %H:%M"),
                bid_type=b.bid_type,
            )
            for b in req.bids
        ]
        res = run_clearing(bids, req.demand_kw, cfg)
        return {
            "marginal_price": res.marginal_price,
            "total_cleared_kw": res.total_cleared_kw,
            "winners": res.winners,
        }
