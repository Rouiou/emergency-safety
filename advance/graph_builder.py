import os
from typing import Dict, Iterable, List, Tuple

import pandas as pd
import time
import random
from dotenv import load_dotenv
from neo4j import GraphDatabase, Session

# Basic label hints for the作业 tables
WORK_LABEL_MAP: Dict[str, str] = {
    "t_dtzy.xlsx": "动土作业",
    "t_dhzy.xlsx": "动火作业",
    "t_dlzy.xlsx": "断路作业",
    "t_dzzy.xlsx": "登高作业",
    "t_lsydzy.xlsx": "临时用电作业",
    "t_mbcdzy.xlsx": "盲板抽堵作业",
    "t_sxkjzy.xlsx": "受限空间作业",
    "t_gczy.xlsx": "高处作业",
}


def _resolve_excel_dir(script_dir: str) -> str:
    data_root = os.getenv("DATA_ROOT")
    if data_root:
        return os.path.join(data_root, "表数据+表结构说明+表介绍")
    return os.path.abspath(os.path.join(script_dir, "..", "数据", "表数据+表结构说明+表介绍"))


def _get_driver():
    load_dotenv()
    uri = os.getenv("NEO4J_URI", "bolt://localhost:7687")
    user = os.getenv("NEO4J_USER")
    password = os.getenv("NEO4J_PASSWORD")
    if not user or not password:
        raise EnvironmentError("NEO4J_USER/NEO4J_PASSWORD are required to build the graph.")
    return GraphDatabase.driver(uri, auth=(user, password))


def _read_excel(path: str) -> pd.DataFrame:
    return pd.read_excel(path, dtype=str)


def _chunk(iterable: Iterable[Dict], size: int = 500) -> Iterable[List[Dict]]:
    batch: List[Dict] = []
    for item in iterable:
        batch.append(item)
        if len(batch) >= size:
            yield batch
            batch = []
    if batch:
        yield batch


def _run_with_retry(session: Session, query: str, params: Dict, retries: int = 5) -> None:
    """
    Execute a write query with simple retry on TransientError (e.g., deadlock).
    """
    attempt = 0
    from neo4j.exceptions import TransientError
    while True:
        try:
            session.run(query, **params).consume()
            return
        except Exception as e:
            if isinstance(e, TransientError) and attempt < retries:
                delay = 0.2 * (2 ** attempt) + random.random() * 0.2
                time.sleep(delay)
                attempt += 1
                continue
            raise


def _merge_enterprises(session: Session, df: pd.DataFrame) -> None:
    rows = df[["org_code", "enterprise_name", "short_name"]].fillna("").to_dict(orient="records")
    query = """
    UNWIND $rows AS row
    MERGE (e:Enterprise {org_code: row.org_code})
    ON CREATE SET e.enterprise_name = row.enterprise_name, e.short_name = row.short_name
    SET e.enterprise_name = coalesce(e.enterprise_name, row.enterprise_name),
        e.short_name = coalesce(e.short_name, row.short_name)
    """
    for batch in _chunk(rows):
        _run_with_retry(session, query, {"rows": batch})


def _merge_processes(session: Session, df: pd.DataFrame) -> None:
    rows = df[["org_code", "process_id", "process_name", "reaction_type_name", "key_monitoring_unit"]].fillna("").to_dict(orient="records")
    query = """
    UNWIND $rows AS row
    MERGE (e:Enterprise {org_code: row.org_code})
    MERGE (p:Process {process_id: row.process_id})
    SET p.process_name = row.process_name,
        p.reaction_type_name = row.reaction_type_name,
        p.key_monitoring_unit = row.key_monitoring_unit
    MERGE (e)-[:HAS_PROCESS {source:'v_process'}]->(p)
    """
    for batch in _chunk(rows):
        _run_with_retry(session, query, {"rows": batch})


def _merge_devices(session: Session, df: pd.DataFrame) -> None:
    cols = ["id", "org_code", "name", "no", "equip_code", "risk_rating_code", "fire_hazard_code"]
    rows = df[cols].fillna("").to_dict(orient="records")
    query = """
    UNWIND $rows AS row
    MERGE (e:Enterprise {org_code: row.org_code})
    MERGE (d:Device {id: row.id})
    SET d.name = row.name,
        d.no = row.no,
        d.equip_code = row.equip_code,
        d.risk_rating_code = row.risk_rating_code,
        d.fire_hazard_code = row.fire_hazard_code
    MERGE (e)-[:HAS_DEVICE {source:'base_device_draft'}]->(d)
    """
    for batch in _chunk(rows):
        _run_with_retry(session, query, {"rows": batch})


def _merge_warehouses(session: Session, df: pd.DataFrame) -> None:
    cols = ["id", "org_code", "warehouse_no", "warehouse_name", "fire_rating", "risk_rating_code"]
    rows = df[cols].fillna("").to_dict(orient="records")
    query = """
    UNWIND $rows AS row
    MERGE (e:Enterprise {org_code: row.org_code})
    MERGE (w:Warehouse {id: row.id})
    SET w.warehouse_no = row.warehouse_no,
        w.warehouse_name = row.warehouse_name,
        w.fire_rating = row.fire_rating,
        w.risk_rating_code = row.risk_rating_code
    MERGE (e)-[:HAS_WAREHOUSE {source:'base_t_warehouse_draft'}]->(w)
    """
    for batch in _chunk(rows):
        _run_with_retry(session, query, {"rows": batch})


def _merge_work_from_v_work(session: Session, df: pd.DataFrame) -> None:
    cols = ["id", "type", "org_code", "zyzbh", "zynr", "zydwlx", "zydwmc", "start_time", "end_time"]
    available = [c for c in cols if c in df.columns]
    rows = df[available].fillna("").to_dict(orient="records")
    query = """
    UNWIND $rows AS row
    MERGE (e:Enterprise {org_code: row.org_code})
    MERGE (w:Work {id: row.id})
    SET w.work_type_code = row.type,
        w.zyzbh = row.zyzbh,
        w.zynr = row.zynr,
        w.zydwlx = row.zydwlx,
        w.zydwmc = row.zydwmc,
        w.start_time = row.start_time,
        w.end_time = row.end_time,
        w.source_table = 'v_work'
    MERGE (e)-[:HAS_WORK {source:'v_work'}]->(w)
    """
    for batch in _chunk(rows):
        _run_with_retry(session, query, {"rows": batch})


def _merge_work_table(session: Session, df: pd.DataFrame, table_name: str) -> None:
    # Normalize key columns across作业表
    cols = ["id", "zyid", "org_code", "zyzbh", "zynr", "zywz", "zydwlx", "zydwmc", "start_time", "end_time"]
    available = [c for c in cols if c in df.columns]
    rows = df[available].fillna("").to_dict(orient="records")
    work_label = WORK_LABEL_MAP.get(table_name, table_name.replace(".xlsx", ""))
    query = f"""
    UNWIND $rows AS row
    MERGE (e:Enterprise {{org_code: row.org_code}})
    MERGE (w:Work {{id: row.id}})
    SET w.work_type = '{work_label}',
        w.zyid = coalesce(row.zyid, w.zyid),
        w.zyzbh = coalesce(row.zyzbh, w.zyzbh),
        w.zynr = coalesce(row.zynr, w.zynr),
        w.zywz = coalesce(row.zywz, w.zywz),
        w.zydwlx = coalesce(row.zydwlx, w.zydwlx),
        w.zydwmc = coalesce(row.zydwmc, w.zydwmc),
        w.start_time = coalesce(row.start_time, w.start_time),
        w.end_time = coalesce(row.end_time, w.end_time),
        w.source_table = '{table_name}'
    MERGE (e)-[:HAS_WORK {{source:'{table_name}'}}]->(w)
    """
    for batch in _chunk(rows):
        _run_with_retry(session, query, {"rows": batch})


def _merge_warnings(session: Session, df: pd.DataFrame) -> None:
    cols = ["work_id", "work_type", "org_code", "zyzbh", "content", "warning_id", "warning_time"]
    rows = df[cols].fillna("").to_dict(orient="records")
    query = """
    UNWIND $rows AS row
    MERGE (warn:Warning {warning_id: row.warning_id})
    SET warn.content = row.content,
        warn.work_type = row.work_type,
        warn.warning_time = row.warning_time,
        warn.zyzbh = row.zyzbh
    WITH row, warn
    OPTIONAL MATCH (w:Work {id: row.work_id})
    FOREACH (_ IN CASE WHEN w IS NULL THEN [] ELSE [1] END |
        MERGE (w)-[:HAS_WARNING]->(warn)
    )
    MERGE (e:Enterprise {org_code: row.org_code})
    MERGE (e)-[:HAS_WARNING {source:'v_work_warning'}]->(warn)
    """
    for batch in _chunk(rows):
        _run_with_retry(session, query, {"rows": batch})


def build_graph(excel_dir: str = None) -> Dict[str, int]:
    """
    Build or refresh the Neo4j graph from the Excel tables.

    Returns a stats dict with counts ingested.
    """
    script_dir = os.path.dirname(os.path.abspath(__file__))
    excel_dir = excel_dir or _resolve_excel_dir(script_dir)

    driver = _get_driver()
    stats: Dict[str, int] = {}

    with driver.session() as session:
        # Enterprises
        ent_path = os.path.join(excel_dir, "base_t_enterprise_draft.xlsx")
        ent_df = _read_excel(ent_path)
        _merge_enterprises(session, ent_df)
        stats["enterprises"] = len(ent_df)

        # Processes
        proc_path = os.path.join(excel_dir, "v_process.xlsx")
        proc_df = _read_excel(proc_path)
        _merge_processes(session, proc_df)
        stats["processes"] = len(proc_df)

        # Devices / Warehouses
        dev_df = _read_excel(os.path.join(excel_dir, "base_device_draft.xlsx"))
        _merge_devices(session, dev_df)
        stats["devices"] = len(dev_df)

        wh_df = _read_excel(os.path.join(excel_dir, "base_t_warehouse_draft.xlsx"))
        _merge_warehouses(session, wh_df)
        stats["warehouses"] = len(wh_df)

        # Works from v_work
        vw_df = _read_excel(os.path.join(excel_dir, "v_work.xlsx"))
        _merge_work_from_v_work(session, vw_df)
        stats["work_v_work"] = len(vw_df)

        # Work detail tables
        work_tables = [
            "t_dtzy.xlsx",
            "t_dhzy.xlsx",
            "t_dlzy.xlsx",
            "t_dzzy.xlsx",
            "t_lsydzy.xlsx",
            "t_mbcdzy.xlsx",
            "t_sxkjzy.xlsx",
            "t_gczy.xlsx",
        ]
        for name in work_tables:
            df = _read_excel(os.path.join(excel_dir, name))
            _merge_work_table(session, df, name)
            stats[f"work_{name}"] = len(df)

        # Warnings
        warn_df = _read_excel(os.path.join(excel_dir, "v_work_warning.xlsx"))
        _merge_warnings(session, warn_df)
        stats["warnings"] = len(warn_df)

    driver.close()
    return stats


if __name__ == "__main__":
    counts = build_graph()
    print("Graph build completed:", counts)
