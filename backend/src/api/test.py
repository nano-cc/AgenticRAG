"""
测试接口 - 用于验证 Backend 和 Celery 的联通性

功能:
1. 发送任务到 Celery
2. 通过 Celery AsyncResult 查询任务状态
3. 通过 SSE 流式返回任务执行进度和结果

注意：所有结果都由 Celery 自动管理，不需要手动操作 Redis
"""
import json
import time
import asyncio
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session
from typing import Dict, Any, Optional, AsyncGenerator
from pydantic import BaseModel, Field
from celery.result import AsyncResult

from ..core.database import get_db
from ..core.config import settings
# 从 tasks 模块导入任务，而不是在 api 中重复定义
from ..tasks.test_tasks import test_celery_task
from ..tasks.celery_app import celery_app

router = APIRouter(prefix="/test", tags=["Test"])


class TestTaskRequest(BaseModel):
    """测试任务请求"""
    message: str = Field(default="Hello from backend", description="测试消息")
    delay: int = Field(default=2, description="Celery 任务延迟（秒）", ge=0, le=30)


class TestTaskResponse(BaseModel):
    """测试任务响应"""
    task_id: str
    status: str
    message: str
    published_to_redis: Optional[bool] = None  # 是否成功发布到 Redis
    result: Optional[Dict[str, Any]] = None
    elapsed_time: float


class TaskProgressResponse(BaseModel):
    """任务进度响应"""
    task_id: str
    status: str
    progress: Optional[Dict[str, Any]] = None
    result: Optional[Dict[str, Any]] = None


@router.post("/task", response_model=TestTaskResponse)
async def create_test_task(
    request: TestTaskRequest,
    db: Session = Depends(get_db),
) -> TestTaskResponse:
    """
    创建测试任务并发送到 Celery

    流程:
    1. Backend 发送任务到 Celery
    2. 返回 task_id
    3. Celery 自动存储结果到 Redis backend

    Args:
        request: 测试请求
        db: 数据库会话

    Returns:
        task_id 和发布状态
    """
    start_time = time.time()

    # 1. 发送任务到 Celery
    celery_task = test_celery_task.delay(
        message=request.message,
        delay=request.delay,
    )

    elapsed_time = time.time() - start_time

    return TestTaskResponse(
        task_id=celery_task.id,
        status='task_published',
        message=f'Task {celery_task.id} published to Celery',
        published_to_redis=True,
        result={
            'queue': 'celery',
            'delay_seconds': request.delay,
            'message': request.message,
        },
        elapsed_time=elapsed_time,
    )


@router.get("/task/{task_id}")
async def get_task_result(task_id: str):
    """
    获取任务执行结果

    流程:
    1. 通过 task_id 查询 Celery 任务状态
    2. 返回任务状态和结果

    Args:
        task_id: 任务 ID

    Returns:
        任务状态和结果
    """
    # 使用 AsyncResult 查询任务状态
    task_result = AsyncResult(task_id, app=celery_app)

    return {
        "task_id": task_id,
        "status": task_result.status,
        "ready": task_result.ready(),
        "successful": task_result.successful() if task_result.ready() else None,
        "result": task_result.result if task_result.ready() else None,
    }


@router.get("/task/{task_id}/stream")
async def stream_task_result(task_id: str):
    """
    流式返回任务执行进度和结果（SSE）

    流程:
    1. 轮询查询任务状态（通过 Celery AsyncResult）
    2. 通过 SSE 推送进度和结果
    3. 任务完成后关闭连接

    Args:
        task_id: 任务 ID

    Returns:
        SSE 流式响应
    """
    async def generate_stream() -> AsyncGenerator[str, None]:
        """生成 SSE 流"""
        task_result = AsyncResult(task_id, app=celery_app)

        try:
            # 推送任务开始
            yield f"data: {json.dumps({'task_id': task_id, 'status': 'started', 'message': 'Task started'})}\n\n"

            # 轮询任务状态
            max_wait = 60  # 最多等待 60 秒
            wait_interval = 0.1  # 100ms 轮询一次，更流畅
            waited = 0
            last_message = None

            while waited < max_wait:
                # 检查任务是否完成
                if task_result.ready():
                    # 任务完成，推送结果
                    result_data = {
                        'task_id': task_id,
                        'status': task_result.status,
                        'result': task_result.result,
                        'successful': task_result.successful(),
                    }
                    yield f"data: {json.dumps(result_data)}\n\n"
                    yield "data: [DONE]\n\n"
                    break

                # 获取进度信息
                progress_data = {
                    'task_id': task_id,
                    'status': task_result.state,
                }

                # 如果有进度信息（PROGRESS 状态）
                if task_result.state == 'PROGRESS' and task_result.info:
                    progress_data.update(task_result.info)
                    
                    # 只在消息变化时推送（避免重复）
                    current_message = task_result.info.get('message')
                    if current_message != last_message:
                        yield f"data: {json.dumps(progress_data)}\n\n"
                        last_message = current_message

                await asyncio.sleep(wait_interval)
                waited += wait_interval

            # 如果超时
            if waited >= max_wait and not task_result.ready():
                yield f"data: {json.dumps({'task_id': task_id, 'status': 'timeout', 'message': 'Task timeout'})}\n\n"
                yield "data: [DONE]\n\n"

        except Exception as e:
            yield f"data: {json.dumps({'task_id': task_id, 'status': 'error', 'message': str(e)})}\n\n"
            yield "data: [DONE]\n\n"

    return StreamingResponse(
        generate_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.get("/celery/ping")
async def test_celery_ping():
    """
    测试 Celery Worker 是否在线

    Returns:
        Worker 状态
    """
    from celery.exceptions import TimeoutError as CeleryTimeoutError

    try:
        # Ping Celery Worker
        ping_result = celery_app.control.inspect(timeout=2).ping()

        if ping_result:
            workers = list(ping_result.keys())
            return {
                "status": "online",
                "workers": workers,
                "worker_count": len(workers),
            }
        else:
            return {
                "status": "no_workers",
                "message": "No Celery workers responded",
            }

    except CeleryTimeoutError:
        return {
            "status": "timeout",
            "message": "No Celery workers responded (timeout)",
        }

    except Exception as e:
        return {
            "status": "error",
            "message": str(e),
        }
