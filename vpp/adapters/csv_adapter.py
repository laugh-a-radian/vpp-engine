"""通用 CSV 负荷适配器：支持字段映射、时间戳格式与负荷单位换算。"""

import csv
from datetime import datetime
from pathlib import Path
from typing import Dict

from ..models import LoadPoint
from .base import BaseAdapter, AdapterResult, FieldMap
from .quality import check_quality
from .registry import register


@register
class CsvLoadAdapter(BaseAdapter):
    name = "csv"

    def load(self, source: str, field_map: FieldMap = None, **kwargs) -> AdapterResult:
        fm = field_map or FieldMap()
        result = AdapterResult(meta={"adapter": self.name, "source": source})
        try:
            with Path(source).open("r", encoding=fm.source_encoding) as f:
                reader = csv.DictReader(f)
                headers = reader.fieldnames or []
                for required in (fm.meter_id, fm.timestamp, fm.load_kw):
                    if required not in headers:
                        result.errors.append(f"CSV 缺少必要列: {required}（实际: {headers}）")
                        return result
                for row in reader:
                    try:
                        ts = datetime.strptime(row[fm.timestamp].strip(), fm.timestamp_format)
                        raw_load = float(row[fm.load_kw])
                        load_kw = self.convert_load_unit(raw_load, fm.load_unit)
                        dt_raw = row.get(fm.day_type, "").strip().lower()
                        if dt_raw in ("workday", "工作日", "1"):
                            dtype = "workday"
                        elif dt_raw in ("nonworkday", "非工作日", "0"):
                            dtype = "nonworkday"
                        else:
                            dtype = "workday" if ts.date().weekday() < 5 else "nonworkday"
                        ab_raw = row.get(fm.is_abnormal, "0").strip().lower()
                        abnormal = ab_raw in ("1", "true", "是", "y")
                        result.points.append(
                            LoadPoint(
                                meter_id=row[fm.meter_id].strip(),
                                timestamp=ts,
                                load_kw=load_kw,
                                day_type=dtype,
                                is_abnormal=abnormal,
                            )
                        )
                    except (ValueError, KeyError) as e:
                        result.errors.append(f"行解析失败 {row}: {e}")
        except (FileNotFoundError, UnicodeDecodeError) as e:
            result.errors.append(str(e))
            return result

        q = check_quality(result.points)
        result.warnings.extend(q["warnings"])
        result.errors.extend(q["errors"])
        result.meta["count"] = len(result.points)
        return result
