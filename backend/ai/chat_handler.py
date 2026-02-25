"""
AI 对话处理
"""
import json
import logging
from openai import AsyncOpenAI
from typing import Dict, Optional

logger = logging.getLogger(__name__)

async def handle_chat(message: str, context: Optional[Dict], config) -> Dict:
    """处理用户对话"""

    system_prompt = """你是一个文件清理助手。用户会告诉你他们想整理什么文件。

你的任务：
1. 理解用户意图
2. 询问必要信息（如果需要）
3. 给出清理建议

可用场景：
- download: 清理下载文件夹
- desktop: 整理桌面
- duplicate: 查找重复文件
- large: 查找大文件
- project: 项目归档
- temp: 清理临时文件

回复格式（JSON）：
{
  "intent": "场景名称或custom",
  "需要询问": "如果需要更多信息，在这里提问",
  "建议": "给用户的建议",
  "action": {
    "type": "scan",
    "scenario": "场景名称",
    "target_path": "可选的目标路径"
  }
}

如果用户的需求不属于预设场景，intent设为"custom"，并给出自定义建议。
"""

    try:
        if config.provider == "openai":
            client = AsyncOpenAI(api_key=config.api_key)
        else:
            client = AsyncOpenAI(
                api_key=config.api_key,
                base_url=config.api_url
            )

        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": message}
        ]

        if context and "history" in context:
            messages = [{"role": "system", "content": system_prompt}] + context["history"] + [{"role": "user", "content": message}]

        response = await client.chat.completions.create(
            model=config.model_name,
            messages=messages,
            temperature=0.7,
        )

        reply = response.choices[0].message.content

        try:
            parsed = json.loads(reply)
            return {
                "type": "structured",
                "data": parsed,
                "raw": reply
            }
        except json.JSONDecodeError:
            return {
                "type": "text",
                "message": reply,
                "raw": reply
            }

    except Exception as e:
        logger.error("AI 调用失败: %s", e)
        return {
            "type": "error",
            "message": f"AI 调用失败: {str(e)}"
        }
