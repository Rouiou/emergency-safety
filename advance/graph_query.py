import os
from typing import Dict, List, Optional, Tuple

from dotenv import load_dotenv
from neo4j import GraphDatabase
from openai import OpenAI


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
        raise EnvironmentError("NEO4J_USER/NEO4J_PASSWORD are required for GraphRAG.")
    return GraphDatabase.driver(uri, auth=(user, password))


def _node_key(node) -> str:
    for key in ("org_code", "process_id", "id", "warning_id", "equip_code", "warehouse_no"):
        if key in node:
            label = next(iter(node.labels))
            return f"{label}:{node.get(key)}"
    # Fallback to label only
    return list(node.labels)[0]


class GraphRAG:
    def __init__(self, client: OpenAI, model_name: str) -> None:
        self._client = client
        self._model = model_name
        self._driver = _get_driver()
        self._router_model = os.getenv("ROUTER_MODEL") or model_name

    def _extract_keywords(self, question: str) -> List[str]:
        prompt = (
            "提取问题中最关键的3-6个实体或术语，用中文返回，逗号分隔，不要解释：\n"
            f"{question}"
        )
        try:
            resp = self._client.chat.completions.create(
                model=self._router_model,
                messages=[{"role": "user", "content": prompt}],
                max_tokens=64,
                temperature=0.2,
            )
            text = resp.choices[0].message.content or ""
            parts = [p.strip() for p in text.replace("\n", ",").split(",") if p.strip()]
            return parts[:6] if parts else []
        except Exception:
            # Fallback: naive splitting
            return [question[:16]]

    def _query_paths(self, keywords: List[str], limit: int = 40):
        cypher = """
        WITH $keywords AS keywords
        CALL {
            WITH keywords
            MATCH (e:Enterprise)
            WHERE any(kw IN keywords WHERE kw <> '' AND (e.enterprise_name CONTAINS kw OR e.short_name CONTAINS kw OR e.org_code CONTAINS kw))
            OPTIONAL MATCH path=(e)-[*1..2]-(n)
            RETURN path
            LIMIT 40
            UNION
            WITH keywords
            MATCH (p:Process)
            WHERE any(kw IN keywords WHERE kw <> '' AND (p.process_name CONTAINS kw OR p.reaction_type_name CONTAINS kw))
            OPTIONAL MATCH path=(p)-[*1..2]-(n)
            RETURN path
            LIMIT 40
            UNION
            WITH keywords
            MATCH (w:Work)
            WHERE any(kw IN keywords WHERE kw <> '' AND (w.work_type CONTAINS kw OR w.zyzbh CONTAINS kw OR w.zynr CONTAINS kw))
            OPTIONAL MATCH path=(w)-[*1..2]-(n)
            RETURN path
            LIMIT 40
        }
        RETURN path
        LIMIT 40
        """
        with self._driver.session() as session:
            result = session.run(cypher, keywords=keywords, limit=limit)
            paths = [record["path"] for record in result if record.get("path")]
            return paths

    def _paths_to_facts(self, paths) -> List[str]:
        triples: List[str] = []
        for path in paths:
            for rel in path.relationships:
                start = rel.start_node
                end = rel.end_node
                s_key = _node_key(start)
                e_key = _node_key(end)
                triples.append(f"{s_key} -[{rel.type}]-> {e_key}")
        # Deduplicate while preserving order
        seen = set()
        uniq = []
        for t in triples:
            if t not in seen:
                uniq.append(t)
                seen.add(t)
        return uniq

    def _llm_answer(self, question: str, facts: List[str]) -> str:
        context = "\n".join(f"- {f}" for f in facts[:80])
        messages = [
            {
                "role": "system",
                "content": "你是一个基于知识图谱回答问题的助手。使用提供的三元组事实进行推理，若信息不足要说明。答案请简洁并指出依据。",
            },
            {
                "role": "user",
                "content": f"问题: {question}\n\n图谱事实:\n{context}",
            },
        ]
        resp = self._client.chat.completions.create(
            model=self._model,
            messages=messages,
            max_tokens=512,
            temperature=0.2,
        )
        return resp.choices[0].message.content or ""

    def answer(self, question: str) -> str:
        keywords = self._extract_keywords(question)
        if not keywords:
            return "未能提取关键词，无法查询图谱。"

        paths = self._query_paths(keywords)
        if not paths:
            return f"图谱中未找到与关键词 {keywords} 相关的节点/关系。"

        facts = self._paths_to_facts(paths)
        return self._llm_answer(question, facts)
