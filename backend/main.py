"""
文件清理助手 - 后端主入口
"""
import os
import logging
import uuid
from pathlib import Path
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel
from typing import Optional, List
import uvicorn

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)

app = FastAPI(title="文件清理助手 API")

# CORS 配置 - 限制为本地前端
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://127.0.0.1:8091", "http://localhost:8091", "http://127.0.0.1:5500", "http://localhost:5500"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ============ 数据模型 ============

class ModelConfig(BaseModel):
    """AI 模型配置"""
    model_config = {"protected_namespaces": ()}

    provider: str = "openai"  # openai / custom
    api_url: Optional[str] = None
    api_key: str
    model_name: str = "gpt-4"

class ScanRequest(BaseModel):
    """扫描请求"""
    scenario: str  # download / desktop / duplicate / large / project / temp
    target_path: Optional[str] = None
    read_level: int = 1  # 1=元数据 2=采样 3=完整

class ChatRequest(BaseModel):
    """对话请求"""
    message: str
    context: Optional[dict] = None

class ExecuteRequest(BaseModel):
    """执行请求"""
    task_id: str
    confirmed: bool = True
    suggestions: Optional[list] = None  # 前端过滤后的 suggestions

# ============ 全局状态 ============

# 从环境变量读取默认 AI 配置（可选，也可通过前端配置页面设置）
_default_api_key = os.environ.get("AI_API_KEY", "")
_default_api_url = os.environ.get("AI_API_URL", "https://dashscope.aliyuncs.com/compatible-mode/v1")
_default_model = os.environ.get("AI_MODEL_NAME", "qwen3-max")

ai_config: Optional[ModelConfig] = ModelConfig(
    provider="custom",
    api_url=_default_api_url,
    api_key=_default_api_key,
    model_name=_default_model,
) if _default_api_key else None
current_tasks = {}

# ============ API 路由 ============

@app.get("/")
async def root():
    """提供前端页面"""
    frontend_path = Path(__file__).parent.parent / "frontend" / "index.html"
    if frontend_path.exists():
        return FileResponse(str(frontend_path), media_type="text/html")
    return {"status": "ok", "app": "文件清理助手"}

@app.post("/api/config/model")
async def set_model_config(config: ModelConfig):
    """设置 AI 模型配置"""
    global ai_config
    ai_config = config
    logger.info("模型配置已更新: provider=%s, model=%s", config.provider, config.model_name)
    return {"status": "ok", "message": "模型配置已更新"}

@app.get("/api/config/model")
async def get_model_config():
    """获取当前模型配置"""
    if ai_config:
        return ai_config.dict()
    return {"provider": None, "configured": False}

@app.post("/api/scan")
async def scan_files(request: ScanRequest):
    """扫描文件（预设场景）"""
    from scanner.scenarios import scan_scenario

    logger.info("开始扫描: scenario=%s, path=%s", request.scenario, request.target_path)
    result = await scan_scenario(
        scenario=request.scenario,
        target_path=request.target_path,
        read_level=request.read_level
    )

    # 用 uuid 生成不可预测的 task ID
    task_id = f"task_{uuid.uuid4().hex[:8]}"
    current_tasks[task_id] = result
    result["task_id"] = task_id

    logger.info("扫描完成: task_id=%s", task_id)
    return result

@app.post("/api/chat")
async def chat(request: ChatRequest):
    """AI 对话"""
    from ai.chat_handler import handle_chat

    if not ai_config:
        return {"error": "请先配置 AI 模型"}

    logger.info("AI 对话请求: %s", request.message[:50])
    response = await handle_chat(
        message=request.message,
        context=request.context,
        config=ai_config
    )

    return response

@app.post("/api/execute")
async def execute_task(request: ExecuteRequest):
    """执行任务"""
    from executor.runner import execute_plan

    if request.task_id not in current_tasks:
        return {"error": "任务不存在"}

    task = current_tasks[request.task_id]

    if not request.confirmed:
        return {"error": "需要用户确认"}

    # 如果前端传了过滤后的 suggestions，用前端的版本
    if request.suggestions is not None:
        task = {**task, "suggestions": request.suggestions}

    logger.info("执行任务: task_id=%s, suggestions=%d", request.task_id, len(task.get("suggestions", [])))
    result = await execute_plan(task)

    return result

@app.post("/api/undo")
async def undo():
    """撤回最近一次操作"""
    from executor.runner import undo_last
    logger.info("撤回操作")
    return await undo_last()

@app.get("/api/undo/info")
async def undo_info():
    """获取可撤回操作信息"""
    from executor.runner import get_undo_info
    return get_undo_info()

@app.get("/api/tasks")
async def list_tasks():
    """获取任务列表"""
    return {"tasks": list(current_tasks.values())}

@app.get("/api/tasks/{task_id}")
async def get_task(task_id: str):
    """获取任务详情"""
    if task_id in current_tasks:
        return current_tasks[task_id]
    return {"error": "任务不存在"}

if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8091)
