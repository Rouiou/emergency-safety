import json
import os
from typing import Dict, List, Any, Tuple

import docx
import pandas as pd

# 映射 schema_doc 表格顺序 -> 实际 Excel 文件名
TABLE_ORDER: List[Tuple[str, str]] = [
    ("base_t_enterprise_draft.xlsx", "企业基本信息表"),
    ("base_t_warehouse_draft.xlsx", "仓库基本信息表"),
    ("enterprise_promise.xlsx", "企业安全生产责任承诺表"),
    ("t_dhzy.xlsx", "动火作业"),
    ("t_dlzy.xlsx", "断路作业"),
    ("t_dtzy.xlsx", "动土作业"),
    ("t_dzzy.xlsx", "吊装作业"),
    ("t_gczy.xlsx", "高处作业"),
    ("t_lsydzy.xlsx", "临时用电"),
    ("t_mbcdzy.xlsx", "盲板抽堵"),
    ("t_sxkjzy.xlsx", "受限空间"),
    ("v_sds.xlsx", "危险品企业关联表"),
    ("v_process.xlsx", "高危工艺关联表"),
    ("v_work_warning.xlsx", "特殊作业超期报警表"),
    ("v_work.xlsx", "特殊作业综合表"),
    ("base_device_draft.xlsx", "生产装置表"),
    ("sys_trouble.xlsx", "企业隐患治理表"),
]

TIME_COLUMNS = {"start_time", "end_time", "zysskssj", "zyssjssj", "create_date", "update_time", "zysqsj", "warning_time"}


def _parse_schema_doc(schema_path: str) -> Dict[str, List[Dict[str, str]]]:
    """
    解析数据库危化数据表结构.docx，按 TABLE_ORDER 顺序对齐。
    返回 {excel_name: [{name, desc, type, length}, ...]}
    """
    if not os.path.exists(schema_path):
        return {}

    doc = docx.Document(schema_path)
    table_schemas: Dict[str, List[Dict[str, str]]] = {}
    for idx, (excel_name, _) in enumerate(TABLE_ORDER):
        if idx >= len(doc.tables):
            break
        rows = doc.tables[idx].rows
        # 跳过表头
        body = rows[1:] if len(rows) > 1 else rows
        cols: List[Dict[str, str]] = []
        for row in body:
            cells = [cell.text.strip() for cell in row.cells]
            if not cells or not cells[0]:
                continue
            name = cells[0]
            desc = cells[1] if len(cells) > 1 else ""
            col_type = cells[2] if len(cells) > 2 else ""
            length = cells[3] if len(cells) > 3 else ""
            cols.append({"name": name, "desc": desc, "type": col_type, "length": length})
        table_schemas[excel_name] = cols
    return table_schemas


def _time_range(series: pd.Series):
    ds = pd.to_datetime(series, errors="coerce")
    ds = ds.dropna()
    if ds.empty:
        return "", ""
    return str(ds.min().date()), str(ds.max().date())


def build_metadata(excel_dir: str, schema_doc_path: str) -> Dict[str, Any]:
    """
    汇总结构化元数据：行数/列名/类型/示例值/时间范围等。
    """
    schema_from_doc = _parse_schema_doc(schema_doc_path)
    metadata: Dict[str, Any] = {}

    for excel_name, friendly_name in TABLE_ORDER:
        path = os.path.join(excel_dir, excel_name)
        if not os.path.exists(path):
            continue

        df = pd.read_excel(path)
        table_info: Dict[str, Any] = {
            "table": excel_name,
            "friendly_name": friendly_name,
            "rows": len(df),
            "cols": df.shape[1],
            "has_org_code": "org_code" in df.columns,
            "columns": [],
            "time_columns": {},
        }

        # 时间范围
        for col in df.columns:
            if col in TIME_COLUMNS:
                start, end = _time_range(df[col])
                if start and end:
                    table_info["time_columns"][col] = {"start": start, "end": end}

        # 列元数据（优先用 docx 描述）
        schema_cols = {c["name"]: c for c in schema_from_doc.get(excel_name, [])}
        for col in df.columns:
            sample_vals = df[col].dropna().astype(str).unique()[:3]
            col_info = {
                "name": col,
                "dtype": str(df[col].dtype),
                "non_null": int(df[col].notna().sum()),
                "sample": list(sample_vals),
            }
            if col in schema_cols:
                col_info.update({
                    "desc": schema_cols[col].get("desc", ""),
                    "type": schema_cols[col].get("type", ""),
                    "length": schema_cols[col].get("length", ""),
                })
            table_info["columns"].append(col_info)

        metadata[excel_name] = table_info

    return metadata


def save_metadata(metadata: Dict[str, Any], out_path: str) -> None:
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(metadata, f, ensure_ascii=False, indent=2)


def load_or_build_metadata(excel_dir: str, schema_doc_path: str, cache_path: str) -> Dict[str, Any]:
    if os.path.exists(cache_path):
        try:
            with open(cache_path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    meta = build_metadata(excel_dir, schema_doc_path)
    try:
        save_metadata(meta, cache_path)
    except Exception:
        pass
    return meta
