# 应急安全智能问答平台

基于 **ReAct Agent + 知识图谱 (Neo4j) + RAG (LlamaIndex) + 表格分析 (DuckDB)** 的化工安全生产智能问答系统。

## 仓库结构

| 文件夹 | 说明 |
|--------|------|
| **baseline/** | LlamaIndex RAG 基线（main.py、embedding、配置等） |
| **advance/** | 进阶后端：ReAct Agent、Neo4j、Milvus、FastAPI 服务 |
| **frontend/** | React + TypeScript + Vite 前端 |

## 技术栈

- **后端**: Python + FastAPI + Neo4j + Milvus + LlamaIndex
- **前端**: React 18 + TypeScript + Vite + Tailwind CSS
- **AI**: SiliconFlow API (Embeddings + LLM)

## 本地运行

详见各子目录内的说明；完整启动步骤见项目内的 **启动指南.md**（若已包含在仓库中）。

## 环境与密钥

- 在 `baseline/` 和 `advance/` 下复制 `.env.example` 为 `.env` 并填写 API Key 等配置。
- 勿将 `.env` 或真实密钥提交到版本库。
