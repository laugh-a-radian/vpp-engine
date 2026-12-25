"""规则配置加载与校验（JSON，零第三方依赖）。"""

import json
from pathlib import Path
from typing import Dict


REQUIRED_SECTIONS = (
    "sampling", "baseline", "validity", "clearing", "settlement"
)


def load_rules(path: str) -> Dict:
    """加载参数化规则配置并做基础结构校验。"""
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(f"规则配置文件不存在: {path}")
    with p.open("r", encoding="utf-8") as f:
        cfg = json.load(f)
    missing = [s for s in REQUIRED_SECTIONS if s not in cfg]
    if missing:
        raise ValueError(f"规则配置缺少必要分段: {missing}")
    if cfg["sampling"]["interval_minutes"] != 15:
        raise ValueError("当前引擎仅支持 15 分钟采样口径")
    return cfg
