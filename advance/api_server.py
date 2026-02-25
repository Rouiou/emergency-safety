"""
应急安全智能问答系统 - FastAPI 服务器
提供RESTful API接口供前端调用
"""
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import List, Optional
from datetime import datetime
import os
import sys

# 添加当前目录到Python路径
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

try:
    from hybrid_qa_agent import HybridQAAgent
except ImportError as e:
    print(f"警告: 无法导入HybridQAAgent: {e}")
    print("请确保hybrid_qa_agent.py及其依赖项可用")
    HybridQAAgent = None

# 创建FastAPI应用
app = FastAPI(
    title="应急安全智能问答 API",
    description="化工安全生产智能问答系统后端接口",
    version="1.0.0"
)

# 配置CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # 生产环境应该指定具体的域名
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 全局变量存储agent实例
agent_instance = None


def get_agent():
    """获取或创建Agent实例"""
    global agent_instance
    if agent_instance is None:
        if HybridQAAgent is None:
            raise HTTPException(
                status_code=500,
                detail="HybridQAAgent类未正确加载，请检查依赖"
            )
        try:
            print("正在初始化HybridQAAgent...")
            agent_instance = HybridQAAgent()
            print("HybridQAAgent初始化成功！")
        except Exception as e:
            print(f"初始化HybridQAAgent失败: {str(e)}")
            raise HTTPException(
                status_code=500,
                detail=f"初始化AI Agent失败: {str(e)}"
            )
    return agent_instance


# 请求和响应模型
class QARequest(BaseModel):
    question: str


class QAResponse(BaseModel):
    answer: str
    query_type: Optional[str] = None
    confidence: Optional[float] = None
    timestamp: str


class BatchQARequest(BaseModel):
    questions: List[str]


class HealthResponse(BaseModel):
    status: str
    message: str
    agent_ready: bool


@app.get("/", response_model=dict)
async def root():
    """根路径"""
    return {
        "message": "应急安全智能问答 API",
        "version": "1.0.0",
        "endpoints": {
            "health": "/health",
            "qa": "/api/qa",
            "batch_qa": "/api/qa/batch",
            "docs": "/docs"
        }
    }


@app.get("/health", response_model=HealthResponse)
async def health_check():
    """健康检查"""
    try:
        # 尝试获取agent实例（但不强制初始化）
        agent_ready = agent_instance is not None
        return HealthResponse(
            status="healthy",
            message="API服务器运行正常",
            agent_ready=agent_ready
        )
    except Exception as e:
        return HealthResponse(
            status="degraded",
            message=f"API运行但Agent未就绪: {str(e)}",
            agent_ready=False
        )


@app.post("/api/qa", response_model=QAResponse)
async def ask_question(request: QARequest):
    """
    单问题查询

    接收自然语言问题，返回AI分析结果
    """
    if not request.question or not request.question.strip():
        raise HTTPException(status_code=400, detail="问题不能为空")

    try:
        # 获取agent实例
        agent = get_agent()

        # 处理问题
        print(f"\n收到问题: {request.question}")
        start_time = datetime.now()

        answer = agent.answer(request.question)

        end_time = datetime.now()
        processing_time = (end_time - start_time).total_seconds()

        print(f"回答生成完成，耗时: {processing_time:.2f}秒")

        # 尝试解析answer中的信息
        query_type = "general"
        confidence = 0.8

        # 如果返回的是字典格式
        if isinstance(answer, dict):
            answer_text = answer.get("answer", str(answer))
            query_type = answer.get("query_type", "general")
            confidence = answer.get("confidence", 0.8)
        else:
            answer_text = str(answer)

        return QAResponse(
            answer=answer_text,
            query_type=query_type,
            confidence=confidence,
            timestamp=datetime.now().isoformat()
        )

    except HTTPException:
        raise
    except Exception as e:
        print(f"处理问题时发生错误: {str(e)}")
        import traceback
        traceback.print_exc()
        raise HTTPException(
            status_code=500,
            detail=f"处理查询时发生错误: {str(e)}"
        )


@app.post("/api/qa/batch")
async def batch_ask_questions(request: BatchQARequest):
    """
    批量问题查询

    接收多个问题，批量返回结果
    """
    if not request.questions:
        raise HTTPException(status_code=400, detail="问题列表不能为空")

    if len(request.questions) > 50:
        raise HTTPException(
            status_code=400,
            detail="批量查询最多支持50个问题"
        )

    try:
        agent = get_agent()
        results = []

        print(f"\n收到批量查询请求，共 {len(request.questions)} 个问题")

        for idx, question in enumerate(request.questions, 1):
            try:
                print(f"[{idx}/{len(request.questions)}] 处理: {question}")

                answer = agent.answer(question)

                # 解析结果
                if isinstance(answer, dict):
                    answer_text = answer.get("answer", str(answer))
                    query_type = answer.get("query_type", "general")
                    confidence = answer.get("confidence", 0.8)
                else:
                    answer_text = str(answer)
                    query_type = "general"
                    confidence = 0.8

                results.append(QAResponse(
                    answer=answer_text,
                    query_type=query_type,
                    confidence=confidence,
                    timestamp=datetime.now().isoformat()
                ))

            except Exception as e:
                print(f"处理第{idx}个问题时出错: {str(e)}")
                results.append(QAResponse(
                    answer=f"查询失败: {str(e)}",
                    query_type="error",
                    confidence=0.0,
                    timestamp=datetime.now().isoformat()
                ))

        print(f"批量查询完成，成功 {len([r for r in results if r.query_type != 'error'])}/{len(results)} 个")
        return results

    except HTTPException:
        raise
    except Exception as e:
        print(f"批量查询时发生错误: {str(e)}")
        import traceback
        traceback.print_exc()
        raise HTTPException(
            status_code=500,
            detail=f"批量查询失败: {str(e)}"
        )


if __name__ == "__main__":
    import uvicorn

    print("=" * 60)
    print("应急安全智能问答 API 服务器")
    print("=" * 60)
    print(f"启动时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"监听地址: http://0.0.0.0:8000")
    print(f"API文档: http://localhost:8000/docs")
    print("=" * 60)

    uvicorn.run(
        app,
        host="0.0.0.0",
        port=8000,
        log_level="info"
    )
