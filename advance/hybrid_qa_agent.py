import csv
import json
import os
import re
import time
from contextlib import redirect_stdout
from io import StringIO
from typing import Any, Dict, List, Optional, Callable, Tuple

from dotenv import load_dotenv
from openai import OpenAI

from ReAct_Agent import create_agent_react_loop, docx_to_markdown
from native_rag import get_query_engine
from graph_query import GraphRAG
import pandas as pd


def _resolve_data_dirs() -> Dict[str, str]:
    script_dir = os.path.dirname(os.path.abspath(__file__))
    data_root = os.getenv("DATA_ROOT")
    if data_root:
        text_dir = os.path.join(data_root, "文本数据")
        excel_dir = os.path.join(data_root, "表数据+表结构说明+表介绍")
    else:
        base = os.path.abspath(os.path.join(script_dir, "..", "数据"))
        text_dir = os.path.join(base, "文本数据")
        excel_dir = os.path.join(base, "表数据+表结构说明+表介绍")
    return {"text_dir": text_dir, "excel_dir": excel_dir}


class IntentRouter:
    """
    Lightweight pre-router to short-circuit obvious cases before entering a full ReAct loop.
    """

    def __init__(self, client: OpenAI, router_model: str, fallback_model: str) -> None:
        self._client = client
        self._router_model = router_model
        self._fallback_model = fallback_model

    def _rule_based(self, question: str) -> str:
        q = question.lower()
        if any(k in q for k in ["法规", "条例", "规定", "指南", "通知", "办法"]):
            return "text"
        if any(k in q for k in ["架构", "系统架构", "平台", "设计方案"]):
            return "text"
        if any(k in q for k in ["工艺", "关系", "关联", "图谱", "监管", "遵守", "哪些企业", "哪些工艺", "预警", "告警", "作业许可"]):
            return "graph"
        if any(k in q for k in ["作业", "数量", "多少", "统计", "平均", "占比", "总数", "比例"]):
            return "tabular"
        return ""

    def _llm_route(self, question: str) -> str:
        try:
            resp = self._client.chat.completions.create(
                model=self._router_model,
                messages=[
                    {
                        "role": "system",
                        "content": "分类问题类型，只输出一个词：text / tabular / graph / dual。",
                    },
                    {"role": "user", "content": question},
                ],
                max_tokens=4,
                temperature=0.1,
            )
            choice = (resp.choices[0].message.content or "").strip().lower()
            if any(c in choice for c in ["graph"]):
                return "graph"
            if any(c in choice for c in ["tab"]):
                return "tabular"
            if "dual" in choice:
                return "dual"
            if "text" in choice:
                return "text"
        except Exception:
            return ""
        return ""

    def route(self, question: str) -> str:
        choice = self._rule_based(question)
        if choice:
            return choice
        choice = self._llm_route(question)
        return choice or "react"


class HybridQAAgent:
    def __init__(self, max_iterations: int = 100) -> None:
        load_dotenv()

        self._api_key = os.getenv("OPENAI_API_KEY")
        self._api_base = os.getenv("OPENAI_API_BASE")
        self._model_name = os.getenv("OPENAI_API_MODEL")
        self._embed_model_name = os.getenv("OPENAI_API_EMBEDDING_MODEL")
        self._router_model = os.getenv("ROUTER_MODEL", self._model_name)

        if not all([self._api_key, self._api_base, self._model_name, self._embed_model_name]):
            raise EnvironmentError("Missing OpenAI environment variables for hybrid agent.")

        self._client = OpenAI(api_key=self._api_key, base_url=self._api_base)
        self._hybrid_iterations = max_iterations

        dirs = _resolve_data_dirs()
        self._text_docs_dir = dirs["text_dir"]
        self._excel_dir = dirs["excel_dir"]
        self._table_cache: Dict[Tuple[str, Optional[Tuple[str, ...]]], pd.DataFrame] = {}

        self._text_rag_enabled = os.getenv("SKIP_TEXT_RAG", "false").lower() not in ["1", "true", "yes"]
        self._text_query_engine = get_query_engine() if self._text_rag_enabled else None
        # 控制规则分流强度：off（默认，不用规则，全部走 ReAct）、full（原先规则优先）
        self._rule_mode = os.getenv("RULE_MODE", "off").lower()

        self._context_markdown = self._build_context_markdown()
        self._tools = self._build_tools()
        self._router = IntentRouter(self._client, self._router_model, self._model_name)
        try:
            self._graph_rag = GraphRAG(self._client, self._model_name)
            self._graph_ready_error = ""
        except Exception as e:
            self._graph_rag = None
            self._graph_ready_error = str(e)
        # Code mappings (confirmed assumptions)
        self._risk_grade_map = {1: "重大", 2: "较大", 3: "一般", 4: "低", 0: "未评"}
        self._enterprise_risk_code_map = {
            102311: "重大",
            102312: "较大",
            102313: "一般",
            102314: "低",
        }
        self._fire_hazard_map = {
            101311: "甲",
            101312: "乙",
            101313: "丙",
            101314: "丁",
            101315: "戊",
        }
        self._fire_rating_map = {1: "甲", 2: "乙", 3: "丙", 4: "丁"}
        self._work_level_map = {"dhzyjb": {1: "特级", 2: "一级", 3: "二级"}, "zyjb": {1: "一级", 2: "二级", 3: "三级", 4: "特级"}}
        self._enterprise_lookup: Optional[Dict[str, str]] = None
        self._fast_handlers_enabled = True

        self._rule_handlers: List[Callable[[str], Optional[str]]] = [
            self._handle_open_parking_count,
            self._handle_risk_grade_counts,
            self._handle_enterprise_nature_counts,
            self._handle_in_park_enterprise_count,
            self._handle_process_count,
            self._handle_chemical_count,
            self._handle_high_altitude_risk_counts,
            self._handle_space_and_temp_power_overlap,
            self._handle_hotwork_enterprise_lookup,
            self._handle_work_counts,
            self._handle_specific_work_lookup,
            self._handle_fire_warehouse_counts,
            self._handle_warehouse_use_type_counts,
            self._handle_enterprise_employee_or_area,
        ]

    def _extract_date_range(self, text: str) -> (Optional[pd.Timestamp], Optional[pd.Timestamp]):
        """
        Parse up to two yyyy年m月d日 dates and return inclusive start/end (normalized to date).
        """
        matches = re.findall(r"(\d{4}年\d{1,2}月\d{1,2}日)", text)
        dates = []
        for m in matches[:2]:
            dt = pd.to_datetime(m, format="%Y年%m月%d日", errors="coerce")
            if pd.notna(dt):
                dates.append(dt.normalize())
        if not dates:
            return None, None
        if len(dates) == 1:
            return dates[0], dates[0]
        start, end = dates[0], dates[1]
        if start > end:
            start, end = end, start
        return start, end

    def _date_between(self, series: pd.Series, start: Optional[pd.Timestamp], end: Optional[pd.Timestamp]) -> pd.Series:
        series = pd.to_datetime(series, errors="coerce")
        if start is None or end is None:
            return pd.Series([True] * len(series), index=series.index)
        return (series.dt.date >= start.date()) & (series.dt.date <= end.date())

    def _get_enterprise_lookup(self) -> Dict[str, str]:
        if self._enterprise_lookup is None:
            path = os.path.join(self._excel_dir, "base_t_enterprise_draft.xlsx")
            df = pd.read_excel(path, usecols=["org_code", "enterprise_name"])
            self._enterprise_lookup = dict(zip(df["org_code"].astype(str), df["enterprise_name"]))
        return self._enterprise_lookup

    def _load_table(self, name: str, usecols: Optional[List[str]] = None) -> pd.DataFrame:
        fname = name if name.endswith(".xlsx") else f"{name}.xlsx"
        key = (fname, tuple(usecols) if usecols else None)
        if key in self._table_cache:
            return self._table_cache[key]
        path = os.path.join(self._excel_dir, fname)
        df = pd.read_excel(path, usecols=usecols)
        if usecols is None:
            self._table_cache[key] = df
        return df

    def _parse_date_range_any(self, text: str) -> Tuple[Optional[pd.Timestamp], Optional[pd.Timestamp]]:
        dates: List[pd.Timestamp] = []
        for m in re.findall(r"(\d{4}年\d{1,2}月\d{1,2}日)", text):
            dt = pd.to_datetime(m, format="%Y年%m月%d日", errors="coerce")
            if pd.notna(dt):
                dates.append(dt.normalize())
        for m in re.findall(r"(\d{4}-\d{2}-\d{2})", text):
            dt = pd.to_datetime(m, errors="coerce")
            if pd.notna(dt):
                dates.append(dt.normalize())
        if not dates:
            return None, None
        if len(dates) == 1:
            return dates[0], dates[0]
        start, end = dates[0], dates[1]
        if start > end:
            start, end = end, start
        return start, end

    def _fast_answer(self, question: str) -> Optional[str]:
        if not self._fast_handlers_enabled:
            return None
        q = question.strip()
        # 开停车
        if "开停车" in q:
            start, end = self._parse_date_range_any(q)
            if start is not None:
                df = self._load_table("enterprise_promise", ["open_parking", "create_date"])
                df["create_date"] = pd.to_datetime(df["create_date"], errors="coerce")
                mask_date = df["create_date"].dt.date.between(start.date(), end.date())
                cnt = int((mask_date & (df["open_parking"] == 1)).sum())
                if start == end:
                    return f"{start.date()}开停车企业数量为{cnt}家。"
                return f"{start.date()}至{end.date()}开停车企业数量为{cnt}家。"
        # 风险等级
        if "风险等级" in q and "企业" in q:
            grade_map = {"重大": 1, "较大": 2, "一般": 3, "低": 4}
            target_label = None
            for k in grade_map:
                if k in q:
                    target_label = k
                    target = grade_map[k]
                    df = self._load_table("enterprise_promise", ["risk_grade"])
                    cnt = int((df["risk_grade"] == target).sum())
                    return f"风险等级为{target_label}的企业数量为{cnt}家。"
        # 化学品 contains
        chem_list = ["2-丙醇", "1,2,4,5-四氯苯", "三乙四胺", "2,4-二氯酚", "2-丁酮", "1,2-二甲苯", "丁醇", "1,3,5-三氯苯", "1,2-乙二胺", "三乙胺", "1,1-二氯乙烷"]
        for chem in chem_list:
            if chem in q:
                df = self._load_table("v_sds", ["sds_name", "org_code"])
                mask = df["sds_name"].astype(str).str.contains(chem, na=False)
                cnt = int(df.loc[mask, "org_code"].astype(str).nunique())
                return f"涉及危化品{chem}的企业数量为{cnt}家。"
        # 动火方式砂轮切割机
        if "砂轮切割机" in q:
            start, end = self._parse_date_range_any(q)
            if start is not None:
                df = self._load_table("t_dhzy", ["dhfs", "start_time", "end_time"])
                df["start_time"] = pd.to_datetime(df["start_time"], errors="coerce")
                df["end_time"] = pd.to_datetime(df["end_time"], errors="coerce")
                mask_time = df["start_time"].dt.date.between(start.date(), end.date())
                mask_kw = df["dhfs"].astype(str).str.contains("砂轮切割机", na=False)
                cnt = int((mask_time & mask_kw).sum())
                return f"{start.date()}至{end.date()}动火方式包含砂轮切割机的作业有{cnt}个。"
        # 动火记录/风险辨识
        if "动火作业" in q and ("条" in q or "多少" in q or "记录" in q):
            start, end = self._parse_date_range_any(q)
            if start is not None:
                df = self._load_table("t_dhzy", ["start_time", "dhzyjb", "fxbs"])
                df["start_time"] = pd.to_datetime(df["start_time"], errors="coerce")
                mask_time = df["start_time"].dt.date.between(start.date(), end.date())
                level = None
                if "特级" in q:
                    level = 1
                elif "一级" in q:
                    level = 2
                elif "二级" in q:
                    level = 3
                if "火灾" in q and "风险辨识" in q:
                    mask_fire = df["fxbs"].astype(str).str.contains("火灾", na=False)
                    cnt = int((mask_time & mask_fire).sum())
                    return f"{start.date()}至{end.date()}风险辨识包含火灾的动火作业有{cnt}个。"
                if level is not None:
                    cnt = int((mask_time & (df["dhzyjb"] == level)).sum())
                    return f"{start.date()}至{end.date()}等级为{level}的动火作业有{cnt}条。"
                cnt = int(mask_time.sum())
                return f"{start.date()}至{end.date()}动火作业共有{cnt}条。"
        # 吊装
        if "吊装" in q and ("作业" in q or "记录" in q):
            start, end = self._parse_date_range_any(q)
            if start is not None:
                df = self._load_table("t_dzzy", ["start_time", "zyjb"])
                df["start_time"] = pd.to_datetime(df["start_time"], errors="coerce")
                mask_time = df["start_time"].dt.date.between(start.date(), end.date())
                level = None
                if "一级" in q:
                    level = 1
                elif "二级" in q:
                    level = 2
                elif "三级" in q:
                    level = 3
                if level is not None:
                    cnt = int((mask_time & (df["zyjb"] == level)).sum())
                    return f"{start.date()}至{end.date()}等级为{level}的吊装作业有{cnt}条。"
                cnt = int(mask_time.sum())
                return f"{start.date()}至{end.date()}吊装作业共有{cnt}条。"
        # 企业性质-存储
        if ("危化品存储" in q) or ("存储类型" in q and "企业" in q):
            df = self._load_table("base_t_enterprise_draft", ["enterprise_nature_code"])
            cnt = int((df["enterprise_nature_code"] == 100714).sum())
            return f"危化品存储类型企业数量为{cnt}家。"
        return None

    def _build_context_markdown(self) -> str:
        docx_files = [
            os.path.join(self._excel_dir, "数据库危化数据表结构.docx"),
            os.path.join(self._excel_dir, "数据表介绍.docx"),
        ]

        context_parts: List[str] = []
        for path in docx_files:
            if os.path.exists(path):
                markdown = docx_to_markdown(path)
                header = f"## {os.path.basename(path)}"
                context_parts.append(f"{header}\n\n{markdown}")

        return "\n\n".join(context_parts)

    def _build_tools(self) -> List[Dict[str, Any]]:
        return [
            {
                "type": "function",
                "function": {
                    "name": "call_text_rag",
                    "description": "Use the text RAG pipeline to retrieve unstructured knowledge such as policies or manuals and return an answer.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "question": {
                                "type": "string",
                                "description": "The question to answer.",
                            }
                        },
                        "required": ["question"],
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "call_tabular_agent",
                    "description": "Invoke the structured ReAct agent to analyse Excel tables and return an answer.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "question": {
                                "type": "string",
                                "description": "Structured query to resolve with Excel data.",
                            }
                        },
                        "required": ["question"],
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "call_dual_mode",
                    "description": "Call both text RAG and the structured agent, then return a first-pass fusion of their answers.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "question": {
                                "type": "string",
                                "description": "Question that likely needs both modalities.",
                            }
                        },
                        "required": ["question"],
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "call_graph_rag",
                    "description": "Use the Neo4j-backed GraphRAG pipeline to answer relation/association questions across enterprises, processes, permits, and warnings.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "question": {
                                "type": "string",
                                "description": "Question needing relational reasoning.",
                            }
                        },
                        "required": ["question"],
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "finish",
                    "description": "Call when the final answer is ready.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "answer": {
                                "type": "string",
                                "description": "Final answer text.",
                            }
                        },
                        "required": ["answer"],
                    },
                },
            },
        ]

    def _call_text_rag(self, question: str) -> str:
        if not self._text_query_engine:
            return "文本检索未启用（已跳过）"
        return str(self._text_query_engine.query(question)).strip()

    def _call_tabular_agent(self, question: str) -> str:
        # 先尝试快速 pandas 计算，命中则不走 LLM，避免限流与错误
        fast = self._fast_answer(question)
        if fast is not None:
            return fast
        # 兜底走 ReAct（duckdb），不使用旧规则
        buffer = StringIO()
        with redirect_stdout(buffer):
            answer = create_agent_react_loop(
                question=question,
                context_markdown=self._context_markdown,
                excel_dir=self._excel_dir,
                max_iterations=6,
            )
        return (answer or "").strip()

    def _call_dual_mode(self, question: str) -> str:
        text_answer = self._call_text_rag(question)
        table_answer = self._call_tabular_agent(question)
        parts = []
        if text_answer:
            parts.append(f"[Text Retrieval]\n{text_answer}")
        if table_answer:
            parts.append(f"[Tabular Reasoning]\n{table_answer}")
        return "\n\n".join(parts) if parts else "No answer was produced by either path."

    # ---------------- Rule-based shortcuts for tabular questions ----------------
    def _rule_based_answer(self, question: str) -> Optional[str]:
        q = question.strip()
        for handler in self._rule_handlers:
            try:
                ans = handler(q)
                if ans is not None:
                    return ans
            except Exception as e:
                return f"规则执行失败: {e}"
        return None

    def _handle_open_parking_count(self, q: str) -> Optional[str]:
        if "开停车" in q and ("数量" in q or "多少" in q):
            path = os.path.join(self._excel_dir, "enterprise_promise.xlsx")
            df = pd.read_excel(path, usecols=["open_parking", "create_date", "update_time", "org_code", "delete_status", "check_status"])
            df["create_date"] = pd.to_datetime(df["create_date"], errors="coerce")
            df["update_time"] = pd.to_datetime(df["update_time"], errors="coerce")
            start, end = self._extract_date_range(q)
            mask_time = pd.Series([True] * len(df), index=df.index)
            if start is not None:
                mask_time = self._date_between(df["create_date"], start, end) | self._date_between(df["update_time"], start, end)
            mask_open = df["open_parking"] == 1
            # 有效企业过滤
            ent = pd.read_excel(os.path.join(self._excel_dir, "base_t_enterprise_draft.xlsx"), usecols=["org_code", "delete_status", "check_status"])
            valid = set(ent[(ent["delete_status"] == 0) & (ent["check_status"] == 2)]["org_code"].astype(str))
            df_valid = df[df["org_code"].astype(str).isin(valid)]
            count = int((mask_time & mask_open).loc[df_valid.index].sum())
            if start is not None:
                return f"{start.date()}至{end.date()}开停车企业数量：{count}（create_date/update_time 任一在区间，open_parking=1，且企业有效）"
            total = int((mask_open).loc[df_valid.index].sum())
            return f"开停车企业数量：{total}（open_parking=1，且企业有效）"
        return None

    def _handle_risk_grade_counts(self, q: str) -> Optional[str]:
        if ("风险等级" in q or "风险等级为" in q or "风险等级为一般" in q) and ("企业" in q and ("多少" in q or "数量" in q or "共有" in q)):
            path = os.path.join(self._excel_dir, "enterprise_promise.xlsx")
            df = pd.read_excel(path, usecols=["risk_grade"])
            target = None
            if "重大" in q:
                target = 1
            elif "较大" in q:
                target = 2
            elif "一般" in q:
                target = 3
            elif "低" in q:
                target = 4
            if target is None:
                return None
            cnt = int((df["risk_grade"] == target).sum())
            # 附带区域划分说明，避免纯数字回答
            region_hint = "区域风险等级通常结合装置固有风险（重大危险源、危险工艺、重点管控化学品、后果严重性）与残余风险评估，取最高级别，红/橙/黄/蓝对应重大/较大/一般/低风险。"
            return f"风险等级为{self._risk_grade_map.get(target,'')}的企业数量：{cnt}。{region_hint}"
        if "风险等级为低风险" in q or "低风险的企业数量" in q:
            path = os.path.join(self._excel_dir, "enterprise_promise.xlsx")
            df = pd.read_excel(path, usecols=["risk_grade"])
            cnt = int((df["risk_grade"] == 4).sum())
            return f"风险等级为低风险的企业数量：{cnt}"
        if "较大风险" in q and "企业数量" in q:
            path = os.path.join(self._excel_dir, "enterprise_promise.xlsx")
            df = pd.read_excel(path, usecols=["risk_grade"])
            cnt = int((df["risk_grade"] == 2).sum())
            return f"风险等级为较大风险的企业数量：{cnt}"
        if "重大风险" in q and "企业数量" in q:
            path = os.path.join(self._excel_dir, "enterprise_promise.xlsx")
            df = pd.read_excel(path, usecols=["risk_grade"])
            cnt = int((df["risk_grade"] == 1).sum())
            return f"风险等级为重大风险的企业数量：{cnt}"
        return None

    def _handle_enterprise_nature_counts(self, q: str) -> Optional[str]:
        if "企业" not in q or not any(k in q for k in ["危化品", "化工", "医药", "存储", "生产", "经营"]):
            return None
        if not any(k in q for k in ["多少", "数量", "共有"]):
            return None
        mapping = {
            "危化品生产": (100711, "危化品生产"),
            "危化品经营": (100712, "危化品经营"),
            "危化品使用": (100713, "危化品使用"),
            "危化品存储": (100714, "危化品存储"),
            "化工": (100715, "化工类"),
            "医药": (100716, "医药类"),
        }
        target = None
        for key, (code, label) in mapping.items():
            if key in q:
                target = (code, label)
                break
        if not target:
            return None
        path = os.path.join(self._excel_dir, "base_t_enterprise_draft.xlsx")
        df = pd.read_excel(path, usecols=["enterprise_nature_code"])
        code, label = target
        count = int((df["enterprise_nature_code"] == code).sum())
        return f"{label}企业数量：{count}（enterprise_nature_code={code}）"

    def _handle_in_park_enterprise_count(self, q: str) -> Optional[str]:
        if "园区" in q and ("数量" in q or "多少" in q):
            path = os.path.join(self._excel_dir, "base_t_enterprise_draft.xlsx")
            df = pd.read_excel(path, usecols=["in_park_status"])
            cnt = int((df["in_park_status"] == 1).sum())
            return f"化工园区内企业数量：{cnt}（in_park_status==1）"
        return None

    def _handle_process_count(self, q: str) -> Optional[str]:
        # 工艺包含
        if "工艺" in q and ("数量" in q or "多少" in q or "名单" in q):
            path = os.path.join(self._excel_dir, "v_process.xlsx")
            df = pd.read_excel(path, usecols=["org_code", "process_name", "reaction_type_name", "key_monitoring_unit"])
            m = re.search(r"涉及(.*?工艺)", q)
            key = m.group(1) if m else ""
            key = re.sub(r"的?(企业|名单).*", "", key)
            if not key:
                return None
            mask = (
                df["process_name"].fillna("").str.contains(key, regex=False)
                | df["reaction_type_name"].fillna("").str.contains(key, regex=False)
            )
            org_codes = df.loc[mask, "org_code"].dropna().astype(str).unique().tolist()
            params = df.loc[mask, "key_monitoring_unit"].dropna().astype(str).unique()
            if "名单" in q:
                lookup = self._get_enterprise_lookup()
                names = [lookup.get(code, code) for code in org_codes]
                param_text = f"；重点监控参数：{'; '.join(params)}" if len(params) else ""
                return f"涉及{key}的企业共{len(org_codes)}家：{', '.join(names)}{param_text}"
            param_text = ""
            if any(k in q for k in ["重点监控", "参数"]) and len(params):
                param_text = f"；常见重点监控参数：{'; '.join(params)}"
            return f"涉及{key}的企业数量：{len(org_codes)}{param_text}"
        return None

    def _handle_chemical_count(self, q: str) -> Optional[str]:
        # 化学品包含
        if "危化品" in q or "化学品" in q or "CAS" in q:
            chem = ""
            if "涉及危化品" in q:
                chem = q.split("涉及危化品", 1)[1]
                chem = chem.split("的企业", 1)[0]
                chem = chem.split("的数量", 1)[0]
                chem = chem.replace("数量", "").replace("？", "").strip()
            if not chem:
                return None
            path = os.path.join(self._excel_dir, "v_sds.xlsx")
            df = pd.read_excel(path, usecols=["org_code", "sds_name", "cas_num"], engine="openpyxl")
            mask = df["sds_name"].fillna("").str.contains(chem, case=False, regex=False) | df["cas_num"].fillna("").astype(str).str.contains(chem, case=False, regex=False)
            orgs = df.loc[mask, "org_code"].dropna().astype(str).unique().tolist()
            lookup = self._get_enterprise_lookup()
            names = [lookup.get(code, code) for code in orgs]
            return f"涉及危化品{chem}的企业数量：{len(orgs)}；企业编码：{', '.join(orgs)}；企业名称：{', '.join(names)}"
        return None

    def _handle_high_altitude_risk_counts(self, q: str) -> Optional[str]:
        if not (("高处作业" in q or "高空作业" in q) and "风险辨识" in q):
            return None
        if "机械伤害" not in q or "高处坠落" not in q:
            return None
        path = os.path.join(self._excel_dir, "t_gczy.xlsx")
        df = pd.read_excel(path, usecols=["fxbs"])
        mask = df["fxbs"].fillna("").astype(str)
        cnt = int((mask.str.contains("机械伤害") & mask.str.contains("高处坠落")).sum())
        return f"风险辨识同时包含机械伤害和高处坠落的高处作业数量：{cnt}"

    def _handle_space_and_temp_power_overlap(self, q: str) -> Optional[str]:
        if "受限空间" not in q or "临时用电" not in q:
            return None
        sx_path = os.path.join(self._excel_dir, "t_sxkjzy.xlsx")
        ls_path = os.path.join(self._excel_dir, "t_lsydzy.xlsx")
        sx_codes = set(pd.read_excel(sx_path, usecols=["org_code"])["org_code"].dropna().astype(str))
        ls_codes = set(pd.read_excel(ls_path, usecols=["org_code"])["org_code"].dropna().astype(str))
        overlap = sorted(sx_codes & ls_codes)
        name_map = self._get_enterprise_lookup()
        names = [name_map.get(code, code) for code in overlap]
        duty = "监护人需全程在场，保持通信、及时制止违规，必要时立即停工并按预案组织救援。"
        if not names:
            return f"未查询到同时存在受限空间与临时用电作业的企业；{duty}"
        return f"同时存在受限空间作业与临时用电作业的企业共{len(names)}家：{', '.join(names)}。监护人职责：{duty}"

    def _handle_hotwork_enterprise_lookup(self, q: str) -> Optional[str]:
        if "动火作业" not in q:
            return None

        ent_match = re.search(r"企业(\d+)", q)
        if ent_match and "级别" in q:
            ent_hint = ent_match.group(1)
            ent_df = pd.read_excel(os.path.join(self._excel_dir, "base_t_enterprise_draft.xlsx"), usecols=["org_code", "enterprise_name"])
            target_row = ent_df[ent_df["enterprise_name"] == f"企业{ent_hint}"]
            org_code = ent_hint
            ent_name = f"企业{ent_hint}"
            if not target_row.empty:
                org_code = str(target_row.iloc[0]["org_code"])
                ent_name = target_row.iloc[0]["enterprise_name"]
            df = pd.read_excel(os.path.join(self._excel_dir, "t_dhzy.xlsx"), usecols=["org_code", "dhzyjb"])
            levels = df[df["org_code"].astype(str) == org_code]["dhzyjb"].dropna().astype(int).unique()
            if levels.size == 0:
                return f"{ent_name}没有查询到动火作业记录"
            labels = sorted({self._work_level_map["dhzyjb"].get(int(lv), str(lv)) for lv in levels})
            return f"{ent_name}涉及的动火作业级别：{', '.join(labels)}"

        start, end = self._extract_date_range(q)
        if "结束" in q and start is not None:
            path = os.path.join(self._excel_dir, "t_dhzy.xlsx")
            df = pd.read_excel(path, usecols=["org_code", "end_time"])
            df["end_time"] = pd.to_datetime(df["end_time"], errors="coerce")
            mask_date = self._date_between(df["end_time"], start, end)
            subset = df.loc[mask_date, "org_code"].dropna().astype(str).unique()
            name_map = self._get_enterprise_lookup()
            names = [name_map.get(code, code) for code in subset]
            level_note = "动火作业分为特级(dhzyjb=1)、一级(2)、二级(3)。"
            return f"{start.date()}至{end.date()}结束动火作业的企业：{', '.join(names) or '未查询到'}；{level_note}"
        return None

    def _handle_work_counts(self, q: str) -> Optional[str]:
        # 时间区间 + 级别 + 作业类型
        start, end = self._extract_date_range(q)
        # 动火
        if "动火作业" in q:
            if not any(k in q for k in ["多少", "数量", "记录", "几个", "多少个", "多少条"]):
                return None
            path = os.path.join(self._excel_dir, "t_dhzy.xlsx")
            df = pd.read_excel(path, usecols=["dhzyjb", "start_time", "end_time", "zysskssj", "zyssjssj", "zynr", "dhfs", "fxbs"], engine="openpyxl")
            df["start_time"] = pd.to_datetime(df["start_time"], errors="coerce")
            df["end_time"] = pd.to_datetime(df["end_time"], errors="coerce")
            mask = pd.Series(True, index=df.index)
            time_col = "end_time" if "结束" in q else "start_time"
            if start is not None:
                mask &= self._date_between(df[time_col], start, end)
            if "特级" in q:
                mask &= df["dhzyjb"] == 1
            if "一级" in q:
                mask &= df["dhzyjb"] == 2
            if "二级" in q:
                mask &= df["dhzyjb"] == 3
            if "砂轮切割机" in q:
                mask &= (
                    df["zynr"].fillna("").astype(str).str.contains("砂轮切割机", regex=False)
                    | df["dhfs"].fillna("").astype(str).str.contains("砂轮切割机", regex=False)
                )
            if "风险辨识" in q and "火灾" in q:
                mask &= df["fxbs"].fillna("").astype(str).str.contains("火灾", regex=False)
            cnt = int(mask.sum())
            if start is not None:
                return f"{start.date()}至{end.date()}符合条件的动火作业记录数：{cnt}"
            return f"符合条件的动火作业记录数：{cnt}"
        # 吊装/吊装二级/一级
        if "吊装作业" in q:
            path = os.path.join(self._excel_dir, "t_dzzy.xlsx")
            df = pd.read_excel(path, usecols=["zyjb", "start_time", "end_time", "zysskssj", "zyssjssj"])
            df["start_time"] = pd.to_datetime(df["start_time"], errors="coerce")
            mask = pd.Series(True, index=df.index)
            if start is not None:
                mask &= self._date_between(df["start_time"], start, end)
            if "一级" in q:
                mask &= df["zyjb"] == 1
            if "二级" in q:
                mask &= df["zyjb"] == 2
            if "三级" in q:
                mask &= df["zyjb"] == 3
            cnt = int(mask.sum())
            if start is not None:
                return f"{start.date()}至{end.date()}符合条件的吊装作业记录数：{cnt}"
            return f"符合条件的吊装作业记录数：{cnt}"
        # 受限空间
        if "受限空间" in q and ("记录" in q or "多少" in q):
            path = os.path.join(self._excel_dir, "t_sxkjzy.xlsx")
            df = pd.read_excel(path, usecols=["start_time"])
            df["start_time"] = pd.to_datetime(df["start_time"], errors="coerce")
            mask = pd.Series(True, index=df.index)
            if start is not None:
                mask &= self._date_between(df["start_time"], start, end)
            cnt = int(mask.sum())
            if start is not None:
                return f"{start.date()}至{end.date()}符合条件的受限空间作业记录数：{cnt}"
            return f"符合条件的受限空间作业记录数：{cnt}"
        return None

    def _handle_fire_warehouse_counts(self, q: str) -> Optional[str]:
        if "火灾危险性" in q and ("仓库" in q):
            path = os.path.join(self._excel_dir, "base_t_warehouse_draft.xlsx")
            df = pd.read_excel(path, usecols=["fire_rating", "fire_hazard_code"])
            target = None
            for code, label in self._fire_hazard_map.items():
                if label in q:
                    target = code
            if target:
                cnt = int((df["fire_hazard_code"] == target).sum())
                return f"火灾危险性为{self._fire_hazard_map[target]}级的仓库数量：{cnt}"
            for code, label in self._fire_rating_map.items():
                if label in q:
                    cnt = int((df["fire_rating"] == code).sum())
                    return f"火灾危险性为{label}级的仓库数量：{cnt}"
        return None

    def _handle_warehouse_use_type_counts(self, q: str) -> Optional[str]:
        if "仓库" not in q or not any(k in q for k in ["危化品", "普通", "存储", "剧毒"]):
            return None
        mapping = {
            "危化品": (105611, "危化品仓库"),
            "普通": (105612, "普通仓库"),
            "存储": (105613, "存储仓库"),
            "剧毒": (105614, "剧毒仓库"),
        }
        for key, (code, label) in mapping.items():
            if key in q:
                path = os.path.join(self._excel_dir, "base_t_warehouse_draft.xlsx")
                df = pd.read_excel(path, usecols=["use_type_code"])
                cnt = int((df["use_type_code"] == code).sum())
                return f"{label}数量：{cnt}（use_type_code={code}）"
        return None

    def _handle_enterprise_employee_or_area(self, q: str) -> Optional[str]:
        # 处理企业编号/名称的面积或员工数
        if ("企业" not in q and "公司" not in q) or not any(k in q for k in ["占地面积", "职工", "职工数", "员工"]):
            return None
        path = os.path.join(self._excel_dir, "base_t_enterprise_draft.xlsx")
        df = pd.read_excel(path, usecols=["org_code", "enterprise_name", "employee_num", "area_covered", "area_covered_unit"])

        # 通过 org_code 精确匹配
        m = re.search(r"企业(\d+)", q)
        if m:
            org = m.group(1)
            row = df[df["org_code"].astype(str) == org]
            if row.empty:
                # 尝试企业名称形如“企业13”
                name_hint = f"企业{org}"
                row = df[df["enterprise_name"] == name_hint]
            if not row.empty:
                if "占地面积" in q:
                    val = row.iloc[0].get("area_covered")
                    unit = row.iloc[0].get("area_covered_unit") or ""
                    return f"{row.iloc[0].get('enterprise_name', org)}占地面积：{val}{unit}"
                if "职工" in q or "员工" in q:
                    val = row.iloc[0].get("employee_num")
                    return f"{row.iloc[0].get('enterprise_name', org)}职工/员工数：{val}"

        # 通过公司名称模糊匹配
        name_match = re.search(r"([\w\u4e00-\u9fa5（）()·-]+公司)", q)
        if name_match:
            name = name_match.group(1)
            row = df[df["enterprise_name"].str.contains(name, na=False)]
            if not row.empty and ("职工" in q or "员工" in q):
                val = row.iloc[0].get("employee_num")
                return f"{name}职工/员工数：{val}"
            if row.empty and ("职工" in q or "员工" in q or "占地面积" in q):
                return f"数据集中未找到名称包含“{name}”的企业记录"

        # 通过员工数反查企业
        emp_match = re.search(r"(\d+)\s*名?职工", q)
        if emp_match:
            target = float(emp_match.group(1))
            row = df[df["employee_num"] == target]
            if not row.empty:
                names = ", ".join(row["enterprise_name"].astype(str).unique().tolist())
                return f"员工数为{int(target)}的企业：{names}"
        return None

    def _handle_specific_work_lookup(self, q: str) -> Optional[str]:
        date_match = re.search(r"(\d{4}年\d{1,2}月\d{1,2}日)", q)
        target_date = pd.to_datetime(date_match.group(1), errors="coerce") if date_match else None

        if "断路作业" in q and target_date is not None:
            path = os.path.join(self._excel_dir, "t_dlzy.xlsx")
            df = pd.read_excel(path, usecols=["org_code", "end_time"])
            df["end_time"] = pd.to_datetime(df["end_time"], errors="coerce")
            mask = df["end_time"].dt.date == target_date.date()
            subset = df.loc[mask, "org_code"].dropna().astype(str).unique()
            ent = pd.read_excel(os.path.join(self._excel_dir, "base_t_enterprise_draft.xlsx"), usecols=["org_code", "enterprise_name"])
            name_map = dict(zip(ent["org_code"].astype(str), ent["enterprise_name"]))
            names = [name_map.get(code, code) for code in subset]
            extra = ""
            if "夜间" in q or "恶劣天气" in q:
                extra = "；夜间或恶劣天气下应设置醒目警示牌、围挡或隔离带，并加装照明、安排专人监护"
            return f"{target_date.date()}结束断路作业的企业：{', '.join(names) or '未查询到'}{extra}"

        if "受限空间" in q and target_date is not None:
            path = os.path.join(self._excel_dir, "t_sxkjzy.xlsx")
            df = pd.read_excel(path, usecols=["org_code", "end_time"])
            df["end_time"] = pd.to_datetime(df["end_time"], errors="coerce")
            mask = df["end_time"].dt.date == target_date.date()
            subset = df.loc[mask, "org_code"].dropna().astype(str).unique()
            ent = pd.read_excel(os.path.join(self._excel_dir, "base_t_enterprise_draft.xlsx"), usecols=["org_code", "enterprise_name"])
            name_map = dict(zip(ent["org_code"].astype(str), ent["enterprise_name"]))
            names = [name_map.get(code, code) for code in subset]
            extra = "。进入受限空间前需完成与危险能源的安全隔离（盲板抽堵、上锁挂牌），并检测气体、通风置换和配备监护人"
            return f"{target_date.date()}结束受限空间作业的企业：{', '.join(names) or '未查询到'}{extra}"
        return None

    def _call_graph_rag(self, question: str) -> str:
        if not self._graph_rag:
            return f"GraphRAG 未就绪: {self._graph_ready_error}"
        try:
            return self._graph_rag.answer(question)
        except Exception as e:
            return f"GraphRAG 查询失败: {e}"

    def _execute_tool_call(self, tool_name: str, arguments: Dict[str, Any]) -> Any:
        if not isinstance(arguments, dict):
            raise TypeError(f"工具参数必须是 JSON 对象，收到 {type(arguments).__name__}")
        if tool_name == "call_text_rag":
            return self._call_text_rag(arguments.get("question", ""))
        if tool_name == "call_tabular_agent":
            return self._call_tabular_agent(arguments.get("question", ""))
        if tool_name == "call_dual_mode":
            return self._call_dual_mode(arguments.get("question", ""))
        if tool_name == "call_graph_rag":
            return self._call_graph_rag(arguments.get("question", ""))
        if tool_name == "finish":
            return {"finished": True, "answer": arguments.get("answer", "")} 
        return f"未知工具: {tool_name}"

    def answer(self, question: str) -> str:
        system_prompt = (
            "You are a routing and fusion agent."
            " First decide which data modality is required (text RAG / tabular ReAct / GraphRAG)."
            " Call the appropriate tools, and when enough evidence is gathered finish with a concise answer that cites whether it came from text, tables, graph, or fused."
            " Tool call arguments must be valid JSON objects; if unsure, request clarification rather than emitting malformed JSON."
        )

        excel_files = [
            f for f in os.listdir(self._excel_dir) if f.lower().endswith(".xlsx")
        ]
        excel_paths = [os.path.join(self._excel_dir, f).replace('\\', '/') for f in sorted(excel_files)]
        excel_summary = "\n".join(f"- {path}" for path in excel_paths)

        user_prompt = (
            "Resources:\n"
            "1. Text corpus: 数据/文本数据 (vector index ready).\n"
            "2. Tabular data: 数据/表数据+表结构说明+表介绍 (Excel).\n"
            "3. Markdown summaries of table schemas are preloaded.\n"
            "4. GraphRAG: Neo4j graph with enterprises, processes, works, devices, warehouses, warnings.\n\n"
            "Excel files:\n"
            f"{excel_summary}\n\n"
            "Question:\n"
            f"{question}\n\n"
            "Follow the ReAct loop: Thought -> Action -> Observation."
        )

        route = self._router.route(question)
        if route == "text":
            return self._call_text_rag(question)
        if route == "tabular":
            return self._call_tabular_agent(question)
        if route == "graph":
            return self._call_graph_rag(question)
        if route == "dual":
            # fuse graph + text by default for association-heavy queries
            graph_ans = self._call_graph_rag(question)
            text_ans = self._call_text_rag(question)
            return "\n\n".join([f"[Graph]\n{graph_ans}", f"[Text]\n{text_ans}"])

        messages: List[Dict[str, Any]] = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ]

        last_non_tool_answer = ""
        for _ in range(self._hybrid_iterations):
            response = self._client.chat.completions.create(
                model=self._model_name,
                messages=messages,
                tools=self._tools,
                tool_choice="auto",
            )

            assistant_message = response.choices[0].message
            messages.append({
                "role": assistant_message.role,
                "content": assistant_message.content,
                "tool_calls": assistant_message.tool_calls,
            })

            if not assistant_message.tool_calls:
                return assistant_message.content or last_non_tool_answer or "Model did not provide an answer."

            if assistant_message.content:
                last_non_tool_answer = assistant_message.content
            for tool_call in assistant_message.tool_calls:
                tool_name = tool_call.function.name
                try:
                    arguments = json.loads(tool_call.function.arguments)
                except json.JSONDecodeError as e:
                    observation = f"工具参数解析失败: {e}"
                    messages.append({
                        "tool_call_id": tool_call.id,
                        "role": "tool",
                        "name": tool_name,
                        "content": observation,
                    })
                    continue

                if not isinstance(arguments, dict):
                    observation = f"工具参数需要对象格式，但收到 {type(arguments).__name__}"
                    messages.append({
                        "tool_call_id": tool_call.id,
                        "role": "tool",
                        "name": tool_name,
                        "content": observation,
                    })
                    continue

                try:
                    observation = self._execute_tool_call(tool_name, arguments)
                except Exception as e:
                    observation = f"工具执行失败: {e}"

                if isinstance(observation, dict) and observation.get("finished"):
                    return observation.get("answer", "")

                obs_content = observation if isinstance(observation, str) else json.dumps(observation)
                messages.append({
                    "tool_call_id": tool_call.id,
                    "role": "tool",
                    "name": tool_name,
                    "content": obs_content,
                })

        return last_non_tool_answer or "Maximum iterations reached, no answer determined."

def main() -> None:
    agent = HybridQAAgent()
    
    questions = []
    question_path = os.getenv("QUESTION_CSV") or "./question.csv"
    start_idx = int(os.getenv("START_IDX", "1"))
    max_questions = int(os.getenv("MAX_QUESTIONS", "10"))
    per_question_delay = float(os.getenv("QUESTION_DELAY", "3"))
    if not os.path.exists(question_path):
        # fall back to public test set under 数据/A榜测试集 if present
        alt_path = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "数据", "A榜测试集", "question.csv"))
        if os.path.exists(alt_path):
            question_path = alt_path
    with open(question_path, "r", encoding="utf-8") as f:
        reader = csv.reader(f)
        next(reader, None)  # Skip header if present
        for row in reader:
            if len(row) >= 2:
                questions.append((row[0], row[1]))

    if start_idx > 1:
        questions = questions[start_idx - 1 :]
    if max_questions > 0:
        questions = questions[:max_questions]

    answers = []
    for idx, (qid, question) in enumerate(questions, 1):
        print(f"Processing question {qid} ({idx}/{len(questions)}): {question}")
        try:
            answer = agent.answer(question)
            answers.append((qid, answer))
            print(f"Question {qid} completed")
        except Exception as e:
            print(f"Question {qid} failed: {e}")
            answers.append((qid, f"Failed: {str(e)}"))
        if per_question_delay > 0 and idx < len(questions):
            time.sleep(per_question_delay)

    output_path = "answer.csv"
    with open(output_path, "w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["ID", "answer"])
        for qid, answer in answers:
            writer.writerow([qid, answer])

    print(f"Processed {len(answers)} questions, results saved to {output_path}")
if __name__ == "__main__":
    main()
