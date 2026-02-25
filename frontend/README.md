# 应急安全智能问答平台 - 前端

化工安全生产智能问答系统的现代化前端界面，基于 React + TypeScript + Vite 构建。

## 功能特性

### 1. 智能问答
- 自然语言查询企业安全信息
- 支持多种查询类型：表格查询、图谱查询、文档检索
- 实时显示查询结果和置信度
- 智能问题建议

### 2. 数据看板
- 企业风险等级分布（饼图）
- 特种作业统计趋势（柱状图）
- 开停车趋势分析（折线图）
- 实时统计数据卡片

### 3. 批量查询
- 支持批量问题处理
- 实时进度显示
- 结果导出为 CSV

### 4. 查询历史
- 保存最近 20 条查询记录
- 快速重新查询
- 历史记录管理

## 技术栈

- **框架**: React 18 + TypeScript
- **构建工具**: Vite
- **样式**: Tailwind CSS
- **UI 组件**: Radix UI
- **图表**: Recharts
- **HTTP 客户端**: Axios
- **图标**: Lucide React

## 安装与运行

### 安装依赖
```bash
npm install
```

### 开发模式
```bash
npm run dev
```

### 构建生产版本
```bash
npm run build
```

### 预览生产版本
```bash
npm run preview
```

## 环境配置

创建 `.env` 文件并配置：

```env
# 后端 API 地址
VITE_API_URL=http://localhost:8000

# 是否使用 Mock 数据（开发时设置为 true）
VITE_USE_MOCK=true
```

## 后端 API 对接

### 端点说明

前端通过以下端点与后端通信：

#### 1. 单问题查询
```http
POST /api/qa
Content-Type: application/json

{
  "question": "2025年3月22日开停车企业有多少家？"
}
```

**响应格式**:
```json
{
  "answer": "根据查询结果，共有5家企业...",
  "query_type": "tabular",
  "confidence": 0.95,
  "timestamp": "2025-01-25T12:00:00Z"
}
```

#### 2. 批量查询
```http
POST /api/qa/batch
Content-Type: application/json

{
  "questions": ["问题1", "问题2", "问题3"]
}
```

#### 3. 获取统计数据
```http
GET /api/statistics
```

#### 4. 获取企业列表
```http
GET /api/enterprises?page=1&page_size=20&risk_level=红色
```

#### 5. 获取作业统计
```http
GET /api/work-statistics?start_date=2025-01-01&end_date=2025-01-25
```

#### 6. 获取预警信息
```http
GET /api/warnings?page=1&page_size=20&level=一级
```

## 后端实现建议

为了完全对接前端，后端需要实现以下 API 端点。请在 `advance/` 目录下创建 `api_server.py`:

```python
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import List, Optional
from datetime import datetime
from hybrid_qa_agent import HybridQAAgent

app = FastAPI(title="应急安全智能问答 API")

# CORS 配置
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 初始化 Agent
agent = HybridQAAgent()

class QARequest(BaseModel):
    question: str

class QAResponse(BaseModel):
    answer: str
    query_type: Optional[str] = None
    confidence: Optional[float] = None
    timestamp: str

@app.post("/api/qa", response_model=QAResponse)
async def ask_question(request: QARequest):
    """单问题查询"""
    try:
        result = agent.answer(request.question)
        return QAResponse(
            answer=str(result),
            timestamp=datetime.now().isoformat()
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
```

## 项目结构

```
frontend/
├── src/
│   ├── components/          # React 组件
│   │   ├── ui/             # UI 基础组件
│   │   ├── QueryInput.tsx  # 查询输入组件
│   │   ├── QueryResult.tsx # 查询结果组件
│   │   ├── QueryHistory.tsx # 查询历史组件
│   │   ├── StatisticsDashboard.tsx # 数据看板组件
│   │   └── BatchQuery.tsx  # 批量查询组件
│   ├── services/           # API 服务
│   │   └── api.ts         # API 客户端
│   ├── types/             # TypeScript 类型定义
│   ├── lib/               # 工具函数
│   ├── App.tsx            # 主应用组件
│   └── main.tsx           # 应用入口
├── public/                # 静态资源
├── index.html            # HTML 模板
├── package.json          # 依赖配置
├── tailwind.config.js    # Tailwind 配置
└── vite.config.ts        # Vite 配置
```

## 设计特点

- 🎨 **现代化 UI**: 采用玻璃态设计（Glassmorphism）
- 🌗 **深色主题**: 默认深色主题，保护眼睛
- 📱 **响应式设计**: 完美适配桌面和移动设备
- ⚡ **高性能**: 使用 Vite 构建，极快的开发体验
- 🔒 **类型安全**: 完整的 TypeScript 支持
- 🎯 **用户体验**: 流畅的动画和交互反馈

## 开发注意事项

1. **Mock 模式**: 开发时设置 `VITE_USE_MOCK=true` 可以在没有后端的情况下测试前端
2. **CORS 配置**: 后端需要配置 CORS 允许前端地址
3. **环境变量**: 确保 `.env` 文件配置正确
4. **类型定义**: 新增 API 时记得更新 `types/index.ts`

## 许可证

© 2025 化工安全生产智能问答平台
