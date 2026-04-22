"""
聊天接口 - 支持流式 SSE 响应

使用 Redis Stream 实现真正的流式推送:
1. POST /chat - 创建任务，立即返回 task_id
2. GET /chat/{task_id}/stream - 从 Redis Stream 读取并 SSE 推送
"""
import json
import time
from redis import asyncio as aioredis
import asyncio
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session
from typing import Dict, Any, Optional, AsyncGenerator
from uuid import UUID
from pydantic import BaseModel, Field

from ..core.database import get_db
from ..models.session import Session as SessionModel
from ..models.message import Message
from ..models.task import Task, TaskStatusEnum
from ..tasks.chat_tasks import stream_chat_task
from ..tasks.celery_app import celery_app
from ..config import get_stream_key, MESSAGE_TYPE, STREAM_CONFIG

router = APIRouter(prefix="/chat", tags=["Chat"])


class ChatRequest(BaseModel):
    """聊天请求"""
    question: str = Field(..., min_length=1, description="用户问题")
    session_id: Optional[UUID] = Field(None, description="会话 ID")


class ChatTaskResponse(BaseModel):
    """聊天任务响应"""
    task_id: str
    status: str
    message: str
    session_id: Optional[UUID] = None


@router.post("", response_model=ChatTaskResponse)
async def create_chat_task(
    request: ChatRequest,
    db: Session = Depends(get_db),
) -> ChatTaskResponse:
    """
    创建聊天任务并发送到 Celery

    流程:
    1. 创建或获取会话
    2. 保存用户消息到数据库
    3. 创建任务记录到 tasks 表
    4. 发送任务到 Celery
    5. 立即返回 task_id（不等待）

    Args:
        request: 聊天请求
        db: 数据库会话

    Returns:
        task_id 和状态
    """
    start_time = time.time()

    # 1. 创建或获取会话
    session_id = request.session_id
    if not session_id:
        session = SessionModel(title=request.question[:50])  # 用问题前 50 字作为标题
        db.add(session)
        db.commit()
        db.refresh(session)
        session_id = session.id
    else:
        session = db.query(SessionModel).filter(
            SessionModel.id == session_id).first()
        if not session:
            raise HTTPException(status_code=404, detail="Session not found")

    # 2. 保存用户消息到数据库
    user_message = Message(
        session_id=session_id,
        role="user",
        content=request.question,
        msg_type="text",
    )
    db.add(user_message)
    db.commit()

    # 3. 创建任务记录到 tasks 表
    task = Task(
        task_type="chat",
        status=TaskStatusEnum.PENDING,
        progress_stage="准备中...",
    )
    db.add(task)
    db.commit()
    db.refresh(task)

    # 4. 发送任务到 Celery
    celery_task = stream_chat_task.delay(
        session_id=str(session_id),
        message=request.question,
        task_id=str(task.id),
    )

    # 5. 更新任务 ID 为 Celery task_id
    # task.id = celery_task.id
    # db.commit()

    elapsed_time = time.time() - start_time

    return ChatTaskResponse(
        task_id=str(task.id),
        status='task_published',
        message=f'Chat task {task.id} published to Celery',
        session_id=session_id,
    )


@router.get("/{task_id}/stream")
async def stream_chat_result(task_id: str):
    """
    流式返回聊天响应（SSE）
    """

    async def generate_stream() -> AsyncGenerator[str, None]:
        """生成 SSE 流"""
        # 获取 Redis Stream Key
        stream_key = get_stream_key("chat", task_id)

        # 异步连接 Redis
        redis = await aioredis.from_url(
            STREAM_CONFIG.get('broker_url', 'redis://redis:6379/0'),
            encoding="utf-8",
            decode_responses=True
        )

        try:
            # 1. 立即发送开始消息
            yield f"data: {json.dumps({'task_id': task_id, 'type': 'started', 'content': '开始接收消息'}, ensure_ascii=False)}\n\n"

            last_message_id = "0"
            waited = 0

            while waited < STREAM_CONFIG.get("max_wait", 60):
                messages = await redis.xread(
                    {stream_key: last_message_id},
                    count=100,
                    block=1000,
                )

                if not messages:
                    waited += 1
                    continue

                waited = 0

                for stream_name, stream_messages in messages:
                    for message_id, message_data in stream_messages:
                        last_message_id = message_id

                        msg_type = message_data.get('type', '')
                        content = message_data.get('content', '')

                        sse_data = {
                            "task_id": task_id,
                            "type": msg_type,
                            "content": content,
                        }

                        if 'token_count' in message_data:
                            sse_data["token_count"] = message_data['token_count']
                        if 'response' in message_data:
                            sse_data["response"] = message_data['response']

                        # 推送 SSE
                        yield f"data: {json.dumps(sse_data, ensure_ascii=False)}\n\n"

                        # --- 核心逻辑：读取到完成消息时清理并退出 ---
                        if msg_type == MESSAGE_TYPE.get("complete", "complete"):
                            yield "data: [DONE]\n\n"

                            # 主动清理：完成任务后立即删除 Redis 中的 Stream Key
                            await redis.delete(stream_key)
                            print(f"[DEBUG] 任务 {task_id} 已完成，Redis Key 已清理")
                            return

            # 超时逻辑
            yield f"data: {json.dumps({'task_id': task_id, 'type': 'error', 'content': 'Timeout'}, ensure_ascii=False)}\n\n"
            yield "data: [DONE]\n\n"

        except Exception as e:
            # 异常逻辑
            yield f"data: {json.dumps({'task_id': task_id, 'type': 'error', 'content': str(e)}, ensure_ascii=False)}\n\n"
            yield "data: [DONE]\n\n"

        finally:
            # --- 最终保底清理 ---
            # 无论是因为完成退出、报错退出，还是客户端主动断开连接
            # 只要这个生成器停止运行，就尝试删除 Key 并关闭连接
            try:
                await redis.delete(stream_key)
                await redis.close()
                print(f"[DEBUG] 流连接已关闭，Key 状态已确认清理")
            except Exception as clean_err:
                print(f"[DEBUG] 清理 Redis 资源时发生错误: {clean_err}")

    return StreamingResponse(
        generate_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.get("/{task_id}")
async def get_chat_result(task_id: str, db: Session = Depends(get_db)):
    """
    获取聊天任务结果（非流式）

    Args:
        task_id: 任务 ID
        db: 数据库会话

    Returns:
        任务状态和结果
    """
    # 查询任务记录
    task = db.query(Task).filter(Task.id == task_id).first()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")

    # 使用 AsyncResult 查询 Celery 任务状态
    task_result = AsyncResult(task_id, app=celery_app)

    return {
        "task_id": task_id,
        "status": task_result.status,
        "ready": task_result.ready(),
        "successful": task_result.successful() if task_result.ready() else None,
        "result": task_result.result if task_result.ready() else None,
        "progress_stage": task.progress_stage if task else None,
    }
