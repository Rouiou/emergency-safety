import os
import re
import json
import traceback
from typing import Any, Dict, List
import uuid

import docx
import duckdb
import numpy as np
import pandas as pd
from openai import OpenAI
from dotenv import load_dotenv

from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.append(str(HERE))

from table_metadata import load_or_build_metadata, TABLE_ORDER

# 运行时上下文（元数据/路径）供工具使用
_TOOL_CONTEXT: Dict[str, Any] = {}
_TABLE_CACHE: Dict[str, pd.DataFrame] = {}
KEYWORD_TABLE_MAP = {
    "动火": ["t_dhzy"],
    "吊装": ["t_dzzy"],
    "仓库": ["base_t_warehouse_draft"],
    "火灾": ["base_t_warehouse_draft"],
    "企业": ["base_t_enterprise_draft"],
    "风险": ["enterprise_promise"],
    "化学品": ["v_sds"],
    "工艺": ["v_process"],
    "作业": ["v_work"],
}


def docx_to_markdown(file_path):
    """将Word文档转换为Markdown格式"""
    doc = docx.Document(file_path)
    markdown_parts = []

    for para in doc.paragraphs:
        if para.text.strip():
            style_name = para.style.name
            text = para.text.strip()

            if style_name.startswith("Heading"):
                level = int(style_name.split()[-1]) if style_name.split()[-1].isdigit() else 1
                markdown_parts.append("#" * level + " " + text)
            else:
                markdown_parts.append(text)

    for table in doc.tables:
        table_md = table_to_markdown(table)
        markdown_parts.append(table_md)

    return "\n\n".join(markdown_parts)


def table_to_markdown(table):
    """将Word表格转换为Markdown表格"""
    rows = []
    for i, row in enumerate(table.rows):
        cells = [cell.text.strip() for cell in row.cells]
        rows.append('| ' + ' | '.join(cells) + ' |')
        if i == 0:
            rows.append('| ' + ' | '.join(['---'] * len(cells)) + ' |')
    return '\n'.join(rows)


def execute_python_code(code: str):
    """受限执行 Python 代码，禁止危险模块/系统操作，仅暴露 pandas/numpy/json/re。"""
    if code is None:
        return "未收到 code 参数"

    # 处理被包裹的 JSON 字符串或代码块，最多解两层
    code_str = str(code).strip()
    for _ in range(2):
        # 去除 ```json 或 ```python 代码块包裹
        if code_str.startswith("```"):
            code_str = code_str.strip("`")
            code_str = code_str.partition("\n")[2] if "\n" in code_str else code_str
        # 如果整体是 {"code": "..."} 形式的 JSON，再解包一层
        if code_str.startswith("{") and '"code"' in code_str:
            try:
                inner = json.loads(code_str)
                if isinstance(inner, dict) and "code" in inner:
                    code_str = inner["code"]
                    continue
            except Exception:
                pass
        break

    code = code_str
    banned_patterns = [
        r"\bimport\s+(os|subprocess|sys|socket|shutil|requests|urllib|http)",
        r"\bfrom\s+(os|subprocess|sys|socket|shutil|requests|urllib|http)\s+import",
        r"open\(",
        r"eval\(",
        r"exec\(",
        "__import__",
        "os.remove",
        "os.rmdir",
    ]
    if any(re.search(pat, code) for pat in banned_patterns):
        return "代码包含潜在危险操作，被拒绝执行。"

    allowed_builtins = {
        "abs": abs,
        "all": all,
        "any": any,
        "bool": bool,
        "dict": dict,
        "enumerate": enumerate,
        "float": float,
        "int": int,
        "len": len,
        "list": list,
        "max": max,
        "min": min,
        "pow": pow,
        "range": range,
        "round": round,
        "set": set,
        "sorted": sorted,
        "str": str,
        "sum": sum,
        "zip": zip,
    }
    sandbox_globals: Dict[str, Any] = {"__builtins__": allowed_builtins, "pd": pd, "np": np, "json": json, "re": re}
    sandbox_locals: Dict[str, Any] = {}

    import sys
    old_stdout = None
    try:
        from io import StringIO

        old_stdout = sys.stdout
        sys.stdout = StringIO()

        exec(code, sandbox_globals, sandbox_locals)

        output = sys.stdout.getvalue()
        sys.stdout = old_stdout

        if "result" in sandbox_locals:
            result = sandbox_locals["result"]
            if output:
                return f"{output}\n结果: {result}"
            return str(result)

        return output if output else "代码执行成功，但没有输出"
    except Exception:
        try:
            if old_stdout is not None:
                sys.stdout = old_stdout
        except Exception:  # noqa: PIE786
            pass
        return f"代码执行失败: {traceback.format_exc()}"


def list_tables() -> str:
    """列出表名、行数、关键时间列。"""
    meta = _TOOL_CONTEXT.get("metadata", {})
    lines = []
    for name, friendly in TABLE_ORDER:
        if name not in meta:
            continue
        info = meta[name]
        time_cols = ", ".join(f"{k}[{v.get('start','')}~{v.get('end','')}]" for k, v in info.get("time_columns", {}).items())
        lines.append(
            f"{name} ({friendly}): rows={info.get('rows')}, org_code={'是' if info.get('has_org_code') else '否'}, time_cols={time_cols or '无'}"
        )
    return "\n".join(lines)


def get_table_schema(table: str) -> Any:
    """返回指定表的字段定义与示例。"""
    meta = _TOOL_CONTEXT.get("metadata", {})
    info = meta.get(table)
    if not info:
        return f"未找到表 {table} 的元数据"
    key_cols = {
        "org_code",
        "risk_grade",
        "open_parking",
        "create_date",
        "start_time",
        "end_time",
        "zysskssj",
        "zyssjssj",
        "dhzyjb",
        "zyjb",
        "dhfs",
        "fxbs",
        "zynr",
        "sds_name",
        "process_name",
        "fire_hazard_code",
        "fire_rating",
        "use_type_code",
    }
    cols = info.get("columns", [])
    prioritized = [c for c in cols if c.get("name") in key_cols]
    remaining = [c for c in cols if c.get("name") not in key_cols]
    selected = (prioritized + remaining)[:40]
    return {
        "table": table,
        "friendly_name": info.get("friendly_name"),
        "rows": info.get("rows"),
        "time_columns": info.get("time_columns", {}),
        "columns": [
            {
                "name": c.get("name"),
                "type": c.get("type") or c.get("dtype"),
                "desc": c.get("desc", ""),
                "sample": c.get("sample", [])[:2],
            }
            for c in selected
        ],
    }


def preview_table(table: str, n: int = 5, columns: List[str] | None = None) -> Any:
    """预览表的前 n 行，可选指定列。"""
    excel_dir = _TOOL_CONTEXT.get("excel_dir")
    if not excel_dir:
        return "未配置 excel_dir"
    path = os.path.join(excel_dir, table)
    if not os.path.exists(path):
        return f"未找到表 {table}"
    try:
        df = pd.read_excel(path, usecols=columns, nrows=n)
        return df.to_dict(orient="records")
    except Exception as e:
        return f"预览失败: {e}"


def get_columns(table: str, max_cols: int = 60) -> Any:
    """返回列名、类型、描述、示例值（截断）。"""
    meta = _TOOL_CONTEXT.get("metadata", {})
    info = meta.get(table)
    if not info:
        return f"未找到表 {table} 的元数据"
    cols = info.get("columns", [])[:max_cols]
    res = []
    for col in cols:
        res.append(
            {
                "name": col.get("name"),
                "type": col.get("type") or col.get("dtype"),
                "desc": col.get("desc", ""),
                "sample": col.get("sample", [])[:2],
            }
        )
    return res


def sample_values(table: str, column: str, n: int = 6) -> Any:
    """返回指定列的少量唯一值。"""
    try:
        df = _load_table(table, usecols=[column])
        uniq = df[column].dropna().astype(str).unique()[:n]
        return list(uniq)
    except Exception as e:
        return f"取样失败: {e}"


def _load_table(table: str, usecols: List[str] | None = None) -> pd.DataFrame:
    """加载 Excel 为 DataFrame，带简单缓存。table 可带/不带 .xlsx 后缀。"""
    excel_dir = _TOOL_CONTEXT.get("excel_dir")
    if not excel_dir:
        raise ValueError("未配置 excel_dir")
    fname = table if table.endswith(".xlsx") else f"{table}.xlsx"
    path = os.path.join(excel_dir, fname)
    if not os.path.exists(path):
        raise FileNotFoundError(f"未找到表 {fname}")
    cache_key = (fname, tuple(usecols) if usecols else None)
    if cache_key in _TABLE_CACHE:
        return _TABLE_CACHE[cache_key]
    df = pd.read_excel(path, usecols=usecols)
    # 仅缓存全量列的加载，节省内存
    if usecols is None:
        _TABLE_CACHE[cache_key] = df
    return df


def query_duckdb(sql: str, tables: List[str] | None = None) -> Any:
    """使用 duckdb 执行 SQL。需要显式传入 tables，将这些 Excel 注册为内存表（表名为去掉后缀的文件名）。"""
    if not sql:
        return "SQL 为空"
    excel_dir = _TOOL_CONTEXT.get("excel_dir")
    if not excel_dir:
        return "未配置 excel_dir"
    if not tables:
        tables = _TOOL_CONTEXT.get("auto_tables") or []
    if not tables:
        return {"error": "未提供 tables，也未能从关键词推测出表，请显式指定。", "sql": sql, "loaded": []}
    con = duckdb.connect(database=":memory:")
    loaded = []
    try:
        to_load = tables or [f for f in os.listdir(excel_dir) if f.endswith(".xlsx")]
        for fname in to_load:
            name = fname.replace(".xlsx", "")
            try:
                df = _load_table(fname)
                con.register(name, df)
                loaded.append(name)
            except Exception:
                # 某些表加载失败时跳过，不中断整体查询
                continue
        res_df = con.execute(sql).fetchdf()
        return {"loaded": loaded, "result": res_df.to_dict(orient="records")}
    except Exception as e:
        return {"error": str(e), "sql": sql, "loaded": loaded}
    finally:
        con.close()


def get_available_tools():
    """定义可用的工具"""
    return [
        {
            "type": "function",
            "function": {
                "name": "list_tables",
                "description": "查看所有表的行数、是否含 org_code、时间列范围（来自元数据）。",
                "parameters": {"type": "object", "properties": {}, "required": []},
            },
        },
        {
            "type": "function",
            "function": {
                "name": "get_columns",
                "description": "查看某表的列名、类型、描述、示例（截断版）。",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "table": {"type": "string", "description": "Excel 文件名，例如 base_t_warehouse_draft.xlsx"},
                        "max_cols": {"type": "integer", "description": "可选：最大列数，默认60", "minimum": 1, "maximum": 200},
                    },
                    "required": ["table"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "get_table_schema",
                "description": "查看某张表的字段定义（来自 schema_doc 元数据），包含描述、类型、示例值、时间范围。",
                "parameters": {
                    "type": "object",
                    "properties": {"table": {"type": "string", "description": "Excel 文件名，例如 base_t_enterprise_draft.xlsx"}},
                    "required": ["table"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "preview_table",
                "description": "读取指定表的前几行，支持选列，便于确认列名/取值。",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "table": {"type": "string", "description": "Excel 文件名"},
                        "n": {"type": "integer", "description": "预览行数，默认5", "minimum": 1, "maximum": 20},
                        "columns": {
                            "type": "array",
                            "description": "可选列名列表，仅加载这些列",
                            "items": {"type": "string"},
                        },
                    },
                    "required": ["table"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "query_duckdb",
                "description": "使用 duckdb 执行 SQL，需显式提供要注册的 Excel 表（表名为去掉后缀的文件名）。",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "sql": {"type": "string", "description": "要执行的 SQL 语句"},
                        "tables": {
                            "type": "array",
                            "description": "需要注册的表文件名（带或不带 .xlsx）。",
                            "items": {"type": "string"},
                        },
                    },
                    "required": ["sql"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "sample_values",
                "description": "查看某列的一小部分唯一值，用于理解取值分布。",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "table": {"type": "string", "description": "Excel 文件名"},
                        "column": {"type": "string", "description": "列名"},
                        "n": {"type": "integer", "description": "返回多少个唯一值，默认6", "minimum": 1, "maximum": 20},
                    },
                    "required": ["table", "column"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "finish",
                "description": "当你已经完成任务并得到最终答案时，调用此工具结束任务。",
                "parameters": {
                    "type": "object",
                    "properties": {"answer": {"type": "string", "description": "任务的最终答案"}},
                    "required": ["answer"],
                },
            },
        },
    ]


def execute_tool_call(tool_name, arguments):
    """执行工具调用"""
    # 容错：递归解包字符串 JSON
    def _unwrap(arg):
        if isinstance(arg, dict):
            return arg
        if isinstance(arg, str):
            text = arg.strip()
            # 去除前后多余引号
            if (text.startswith('"') and text.endswith('"')) or (text.startswith("'") and text.endswith("'")):
                text = text[1:-1]
            try:
                parsed = json.loads(text)
            except Exception:
                return arg
            # 如果解析后还是字符串，再尝试一次
            if isinstance(parsed, str):
                return _unwrap(parsed)
            return parsed
        return arg

    arguments = _unwrap(arguments)

    if tool_name == "list_tables":
        return list_tables()
    if tool_name == "get_columns":
        return get_columns(arguments.get("table"), arguments.get("max_cols", 60))
    if tool_name == "get_table_schema":
        return get_table_schema(arguments.get("table"))
    if tool_name == "preview_table":
        return preview_table(arguments.get("table"), arguments.get("n", 5), arguments.get("columns"))
    if tool_name == "query_duckdb":
        return query_duckdb(arguments.get("sql"), arguments.get("tables"))
    if tool_name == "sample_values":
        return sample_values(arguments.get("table"), arguments.get("column"), arguments.get("n", 6))
    if tool_name == "finish":
        return {"finished": True, "answer": arguments.get("answer")}
    return "未知工具"


def create_agent_react_loop(question, context_markdown, excel_dir, max_iterations=10):
    """
    使用 ReAct (Reason+Act) 范式创建智能体并处理问题。

    Args:
        question (str): 用户问题。
        context_markdown (str): 上下文 markdown 文档。
        excel_dir (str): Excel 文件目录。
        max_iterations (int): 最大迭代次数。

    Returns:
        str: 最终答案或达到最大迭代次数的提示。
    """
    # --- 1. 初始化环境和客户端 ---
    load_dotenv()
    client = OpenAI(
        api_key=os.getenv("OPENAI_API_KEY"),
        base_url=os.getenv("OPENAI_API_BASE")
    )
    model_name = os.getenv("OPENAI_API_MODEL")
    tools = get_available_tools()

    # --- 2. 构建初始提示词 + 元数据 ---
    excel_files = [f for f in os.listdir(excel_dir) if f.endswith('.xlsx')]
    excel_paths = [os.path.join(excel_dir, f).replace('\\', '/') for f in excel_files]

    schema_doc_path = os.path.join(excel_dir, "数据库危化数据表结构.docx")
    meta_cache_path = os.path.join(excel_dir, "metadata.json")
    metadata = load_or_build_metadata(excel_dir, schema_doc_path, meta_cache_path)

    def _build_structured_meta(meta: Dict[str, Any], max_cols: int = 14) -> str:
        key_cols = {
            "org_code",
            "risk_grade",
            "open_parking",
            "create_date",
            "start_time",
            "end_time",
            "zysskssj",
            "zyssjssj",
            "dhzyjb",
            "zyjb",
            "dhfs",
            "fxbs",
            "zynr",
            "sds_name",
            "process_name",
            "fire_hazard_code",
            "fire_rating",
            "use_type_code",
        }

        def _fmt_col(col: Dict[str, Any]) -> str:
            dtype = col.get("type") or col.get("dtype") or ""
            desc = col.get("desc", "")
            sample_vals = col.get("sample", []) or []
            sample = f" eg {sample_vals[0]}" if sample_vals else ""
            desc_part = f" -- {desc}" if desc else ""
            return f"{col.get('name')} {dtype}{desc_part}{sample}"

        lines = []
        for name, friendly in TABLE_ORDER:
            info = meta.get(name)
            if not info:
                continue
            cols = info.get("columns", [])
            prioritized = [c for c in cols if c.get("name") in key_cols]
            remaining = [c for c in cols if c.get("name") not in key_cols]
            selected = (prioritized + remaining)[:max_cols]
            col_desc = "; ".join(_fmt_col(c) for c in selected)
            times = ", ".join(f"{k}[{v.get('start','')}~{v.get('end','')}]" for k, v in info.get("time_columns", {}).items())
            lines.append(
                f"{name} ({friendly}) rows={info.get('rows')} org_code={'是' if info.get('has_org_code') else '否'} "
                f"time={times or '无'} cols: {col_desc}"
            )
        return "\n".join(lines)

    metadata_summary = _build_structured_meta(metadata)

    def _auto_tables_from_question(q: str) -> List[str]:
        q = q or ""
        hits: List[str] = []
        for kw, tbls in KEYWORD_TABLE_MAP.items():
            if kw in q:
                hits.extend(tbls)
        # 去重保持顺序
        seen = set()
        dedup = []
        for t in hits:
            if t not in seen:
                dedup.append(t)
                seen.add(t)
        return dedup

    auto_tables = _auto_tables_from_question(question)
    _TOOL_CONTEXT.update({"excel_dir": excel_dir, "metadata": metadata, "auto_tables": auto_tables})

    def _parse_tool_calls(message) -> List[Dict[str, Any]]:
        """兼容 Qwen 等模型输出，解析 tool_calls / function_call / <tool_call> 包裹，统一转 dict."""

        def _tc_to_dict(tc) -> Dict[str, Any]:
            """将 tool_call 对象/字典统一成 {id, function:{name,arguments}}。"""
            if isinstance(tc, dict):
                fn = tc.get("function", {}) if isinstance(tc.get("function"), dict) else {}
                return {
                    "id": tc.get("id") or str(uuid.uuid4()),
                    "type": tc.get("type") or "function",
                    "function": {
                        "name": fn.get("name") or tc.get("name"),
                        "arguments": fn.get("arguments") or tc.get("arguments") or "{}",
                    },
                }
            # OpenAI/Qwen tool_call objects
            fn = getattr(tc, "function", None)
            name = getattr(fn, "name", None) if fn else None
            args = getattr(fn, "arguments", None) if fn else None
            return {
                "id": getattr(tc, "id", None) or str(uuid.uuid4()),
                "type": getattr(tc, "type", None) or "function",
                "function": {
                    "name": name,
                    "arguments": args or "{}",
                },
            }

        if getattr(message, "tool_calls", None):
            return [_tc_to_dict(tc) for tc in message.tool_calls]

        def _strip_wrappers(text: str) -> str:
            t = text.strip()
            for wrapper in ("```json", "```python", "```"):
                if t.startswith(wrapper):
                    t = t[len(wrapper):]
            if t.endswith("```"):
                t = t[:-3]
            if t.startswith("<tool_call>") and t.endswith("</tool_call>"):
                t = t[len("<tool_call>"):-len("</tool_call>")]
            return t.strip()

        # Qwen 可能放在 function_call 字段
        if getattr(message, "function_call", None):
            fc = message.function_call
            name = getattr(fc, "name", None)
            args = getattr(fc, "arguments", "") or "{}"
            return [
                {
                    "id": str(uuid.uuid4()),
                    "type": "function",
                    "function": {
                        "name": name,
                        "arguments": args,
                    },
                }
            ]

        content = message.content or ""
        candidates = []
        stripped = _strip_wrappers(content)
        try:
            parsed = json.loads(stripped)
            candidates.append(parsed)
        except Exception:
            pass

        # 如果是纯文本，尝试查找内嵌 JSON
        if not candidates and "{" in stripped and "}" in stripped:
            try:
                inner = stripped[stripped.index("{"): stripped.rindex("}") + 1]
                parsed = json.loads(inner)
                candidates.append(parsed)
            except Exception:
                pass

        tool_calls: List[Dict[str, Any]] = []
        for cand in candidates:
            if isinstance(cand, dict) and "function_call" in cand:
                fc = cand["function_call"]
                tool_calls.append(
                    {
                        "id": str(uuid.uuid4()),
                        "type": "function",
                        "function": {
                            "name": fc.get("name"),
                            "arguments": json.dumps(fc.get("arguments", {}), ensure_ascii=False) if isinstance(fc.get("arguments"), dict) else str(fc.get("arguments", "")),
                        },
                    }
                )
            elif isinstance(cand, dict) and cand.get("tool") and cand.get("params") is not None:
                tool_calls.append(
                    {
                        "id": str(uuid.uuid4()),
                        "type": "function",
                        "function": {
                            "name": cand.get("tool"),
                            "arguments": json.dumps(cand.get("params", {}), ensure_ascii=False) if isinstance(cand.get("params"), dict) else str(cand.get("params", "")),
                        },
                    }
                )
            elif isinstance(cand, dict) and cand.get("name") and cand.get("arguments") is not None:
                tool_calls.append(
                    {
                        "id": str(uuid.uuid4()),
                        "type": "function",
                        "function": {
                            "name": cand.get("name"),
                            "arguments": json.dumps(cand.get("arguments", {}), ensure_ascii=False) if isinstance(cand.get("arguments"), dict) else str(cand.get("arguments", "")),
                        },
                    }
                )

        return tool_calls

    key_columns_hint = (
        "动火: t_dhzy(start_time,end_time,dhzyjb,dhfs,fxbs,zynr); 吊装: t_dzzy(start_time,end_time,zyjb); "
        "作业视图: v_work(type,zyjb,start_time,end_time); 风险/开停车: enterprise_promise(risk_grade,open_parking,create_date); "
        "仓库: base_t_warehouse_draft(fire_hazard_code,use_type_code,warehouse_name); 化学品: v_sds(sds_name,org_code); 工艺: v_process(process_name,reaction_type_name,org_code)"
    )

    few_shot = """【Few-shot】
Q: 乙级(101312)仓库有多少个？
A: select count(*) as cnt from base_t_warehouse_draft where fire_hazard_code=101312;
Tables: base_t_warehouse_draft.xlsx

Q: 2025年3月22日开停车企业数量？
A: select count(*) as cnt from enterprise_promise where open_parking=1 and create_date between '2025-03-22' and '2025-03-22';
Tables: enterprise_promise.xlsx

Q: 2023-05-23~2023-05-26 动火方式含砂轮切割机数量？
A: select count(*) as cnt from t_dhzy where (start_time between '2023-05-23' and '2023-05-26' or end_time between '2023-05-23' and '2023-05-26') and dhfs ilike '%砂轮切割机%';
Tables: t_dhzy.xlsx

Q: 2025年7月1日至7月15日按作业级别统计吊装数量？
A: select zyjb, count(*) as cnt from t_dzzy where start_time between '2025-07-01' and '2025-07-15' group by zyjb order by zyjb;
Tables: t_dzzy.xlsx

Q: 使用2-丙醇的企业有多少家？
A: select count(distinct org_code) as cnt from v_sds where sds_name ilike '%2-丙醇%';
Tables: v_sds.xlsx

Q: 有重氮化工艺的企业列表？
A: select distinct org_code from v_process where process_name ilike '%重氮化%' or reaction_type_name ilike '%重氮化%';
Tables: v_process.xlsx
"""

    system_prompt = f"""你是一个遵循 ReAct 的表格智能分析员，必须先规划再行动，并严格使用提供的元数据与工具。

【关键约束】
- 信任元数据：字段定义以 schema_doc 生成的元数据为准，不要臆测新字段名/类型/枚举。
- 主要用 query_duckdb 执行 SQL；仅在不确定列名/取值时使用 get_columns/sample_values/preview_table。调用 query_duckdb 时必须显式传 tables 列表。
- SQL 必须是完整可执行字符串，直接内联日期/级别/关键词，禁止占位符或未定义变量。
- 可用关键词自动表映射：{KEYWORD_TABLE_MAP}。若未指定 tables，将默认使用关键词推测到的表（如有）。
- 表选择：风险/开停车 enterprise_promise；企业属性 base_t_enterprise_draft；动火 t_dhzy；吊装 t_dzzy；化学品 v_sds；工艺 v_process；汇总 v_work；报警 v_work_warning；仓库 base_t_warehouse_draft（fire_hazard_code 101311-101315=甲乙丙丁戊）。
- 时间字段：默认用 start_time 区间（单日则 start=end）；若包含作业方式/风险辨识/内容匹配（dhfs/fxbs/zynr），用 (start_time between ... OR end_time between ...) 并集，避免跨日遗漏。
- 级别映射：动火 dhzyjb 1特 2一 3二；吊装/高处 zyjb 1一 2二 3三 4四；v_work.type 1动火 2受限 3盲板 4高处 5吊装 6临时用电 7动土 8断路；风险等级 1重大 2较大 3一般 4低。
- 企业有效过滤仅在需要“有效企业名单/数量”时，使用 base_t_enterprise_draft 且 delete_status=0 AND check_status=2；纯风险/开停车统计直接查 enterprise_promise。
- 化学品匹配 v_sds.sds_name ilike '%关键词%'；工艺匹配 v_process.process_name/reaction_type_name ilike。
- 仓库火灾危险性：fire_hazard_code 101311-101315=甲/乙/丙/丁/戊。
- 错误闭环：若 query_duckdb 返回 error，将错误和 SQL 视为观察，改写 SQL 再尝试一次。
- 常用列提示：{key_columns_hint}。
- 工具调用规范：严禁输出 <tool_call> 文本格式；当需要工具时，使用 OpenAI tool_calls JSON（type=function，function.name/arguments）。调用工具时不要再输出自然语言说明。

【执行提示】
- 步骤：解析问题→锁定表和列→必要时用 get_columns/sample_values 确认→构造单条完整 SQL（带 tables 列表）→query_duckdb→finish。
- 开停车：enterprise_promise.create_date 过滤，open_parking=1；不要用 update_time。
- 风险等级：enterprise_promise.risk_grade 直接过滤（重大/较大/一般/低 → 1/2/3/4）。
- 动火/吊装：默认 start_time；含文本匹配时并集 start_time/end_time；多级别统计用 group by。
- 化学品/工艺：按关键词 ilike，count(distinct org_code)，若要企业名再 join 有效企业。
- 单日期：start=end，中文日期需转为 YYYY-MM-DD。一次查询拿数，立即 finish。

{few_shot}"""

    # 截断上下文以降低 token 消耗
    max_ctx_chars = 2000
    context_markdown_trim = (context_markdown[:max_ctx_chars] + "...(已截断)") if len(context_markdown) > max_ctx_chars else context_markdown

    user_prompt = f"""【元数据概览（可信，源自 schema_doc）】
{metadata_summary}

【可用 Excel 文件】
{chr(10).join(f'- `{path}`' for path in excel_paths)}

【自动表选择建议】
{', '.join(auto_tables) or '未命中关键词，请在 query_duckdb 时显式填写 tables'}

【文档摘录（截断版，{max_ctx_chars} 字符内）】
{context_markdown_trim}

【用户问题】
{question}

请先给出计划，再开始使用工具。"""

    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt}
    ]

    # --- 3. ReAct 循环 ---
    for i in range(max_iterations):
        print(f"\n\033[95m--- 第 {i + 1} 轮 ---\033[0m")

        response = client.chat.completions.create(
            model=model_name,
            messages=messages,
            tools=tools,
            tool_choice="auto"
        )

        assistant_message = response.choices[0].message

        # 将模型的思考和行动请求添加到历史记录
        messages.append(assistant_message)

        tool_calls = _parse_tool_calls(assistant_message)
        if not tool_calls:
            print("\033[93m模型没有调用工具，正在结束任务。\033[0m")
            return assistant_message.content or "模型没有提供最终答案。"

        last_tool_msg = None
        for tool_call in tool_calls:
            tool_name = tool_call["function"]["name"]
            try:
                arguments = json.loads(tool_call["function"]["arguments"])
            except json.JSONDecodeError as e:
                observation = f"工具参数解析失败，请返回有效 JSON: {e}"
                messages.append({
                    "role": "tool",
                    "tool_call_id": tool_call.get("id"),
                    "name": tool_name,
                    "content": observation,
                })
                continue

            if not isinstance(arguments, dict):
                # 容错：尝试再次解析字符串形式的 JSON
                if isinstance(arguments, str):
                    try:
                        arguments_parsed = json.loads(arguments)
                        if isinstance(arguments_parsed, dict):
                            arguments = arguments_parsed
                        else:
                            raise ValueError
                    except Exception:
                        observation = f"工具参数需要 JSON 对象，但收到 {type(arguments).__name__}"
                        messages.append({
                            "role": "tool",
                            "tool_call_id": tool_call.get("id"),
                            "name": tool_name,
                            "content": observation,
                        })
                        continue
                else:
                    observation = f"工具参数需要 JSON 对象，但收到 {type(arguments).__name__}"
                    messages.append({
                        "role": "tool",
                        "tool_call_id": tool_call.get("id"),
                        "name": tool_name,
                        "content": observation,
                    })
                    continue

            # 打印思考和行动
            if assistant_message.content:
                print(f"\033[92m【思考】\n{assistant_message.content}\033[0m")
            print(f"\033[94m【行动】: 调用工具 `{tool_name}`\n参数: {arguments}\033[0m")

            # 执行工具调用 (行动)
            try:
                observation = execute_tool_call(tool_name, arguments)
            except Exception as e:
                observation = f"工具执行失败: {e}"

            # 检查是否是结束信号
            if isinstance(observation, dict) and observation.get("finished"):
                print(f"\n\033[92m【最终答案】\n{observation.get('answer')}\033[0m")
                return observation.get("answer")

            # 打印观察结果
            print(f"\033[93m【观察】\n{observation}\033[0m")

            # 将观察结果添加到历史记录
            last_tool_msg = {
                "tool_call_id": tool_call.get("id"),
                "role": "tool",
                "name": tool_name,
                "content": str(observation),
            }
            messages.append(last_tool_msg)

        # 内存裁剪：仅保留 system、user、最近一轮助手和最近一次工具输出
        base_msgs = messages[:2]
        trimmed: List[Dict[str, Any]] = base_msgs + [assistant_message]
        if last_tool_msg:
            trimmed.append(last_tool_msg)
        messages = trimmed

    return f"已达到最大迭代次数 ({max_iterations}次)，任务终止。"


def main():
    # 设置路径
    script_dir = os.path.dirname(os.path.abspath(__file__))
    data_root = os.getenv("DATA_ROOT")
    if data_root:
        data_dir = os.path.join(data_root, "表数据+表结构说明+表介绍")
    else:
        data_dir = os.path.join(script_dir, "..", "数据", "表数据+表结构说明+表介绍")
    
    # 转换docx文档为markdown
    docx_files = [
        os.path.join(data_dir, "数据库危化数据表结构.docx"),
        os.path.join(data_dir, "数据表介绍.docx")
    ]
    
    context_parts = []
    for docx_file in docx_files:
        if os.path.exists(docx_file):
            markdown = docx_to_markdown(docx_file)
            context_parts.append(f"## {os.path.basename(docx_file)}\n\n{markdown}")
    
    context_markdown = "\n\n".join(context_parts)
    
    # 测试问题
    question = "2025年3月22日开停车企业数量？"
    
    print(f"问题: {question}\n")
    # 注意：传递给 agent 的 excel 目录也应该是包含 Excel 文件的目录
    excel_data_dir = data_dir
    answer = create_agent_react_loop(question, context_markdown, excel_data_dir, max_iterations=15)
    print(f"\n最终返回: {answer}")


if __name__ == "__main__":
    main()
