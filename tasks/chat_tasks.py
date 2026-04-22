"""
聊天相关异步任务

集成 LangGraph Agent Engine + Redis Stream 流式推送
支持会话上下文
"""
from celery.utils.log import get_task_logger
from ..engine import create_chat_graph, build_context_from_session
from ..config import get_stream_key, create_message, MESSAGE_TYPE, STREAM_CONFIG
from ..core.database import SessionLocal, get_db_context
from ..models import Session, Message, Task as TaskModel, TaskStatusEnum
from .celery_app import celery_app
import asyncio
import redis
from celery import Task
from typing import Dict, Any

logger = get_task_logger(__name__)


class ChatTask(Task):
    """聊天任务基类"""

    _db = None

    @property
    def db(self):
        """获取数据库会话"""
        if self._db is None:
            self._db = SessionLocal()
        return self._db

    def after_return(self, *args, **kwargs):
        """任务完成后清理数据库会话"""
        if self._db is not None:
            self._db.close()
            self._db = None


@celery_app.task(base=ChatTask, bind=True)
def stream_chat_task(
    self,
    session_id: str,
    message: str,
    task_id: str,
) -> Dict[str, Any]:
    """
    流式聊天任务 - 使用 LangGraph + Redis Stream

    流程:
    1. 从数据库读取历史消息构建上下文
    2. 创建 LangGraph
    3. 执行 graph.astream_events() 监听 token
    4. 将 token 写入 Redis Stream
    5. 保存最终结果到数据库

    Args:
        session_id: 会话 ID
        message: 用户消息
        task_id: 任务 ID

    Returns:
        聊天响应
    """
    # 获取 Redis Stream Key
    stream_key = get_stream_key("chat", task_id)

    # 连接 Redis
    redis_client = redis.from_url(STREAM_CONFIG.get(
        'broker_url', 'redis://redis:6379/0'))

    logger.info(f"开始处理会话 {session_id}, 消息：{message}")

    try:
        # 发送开始消息
        redis_client.xadd(
            stream_key,
            create_message(
                type=MESSAGE_TYPE["started"],
                content="正在加载上下文...",
            ),
            maxlen=1000,
        )

        # 1. 从数据库读取历史消息构建上下文
        context_messages = []
        try:
            # 使用同步方式查询数据库
            with get_db_context() as db_session:
                context_messages = build_context_from_session_sync(
                    session_id, db_session)
                logger.info(f"加载了 {len(context_messages)} 条历史消息")
        except Exception as e:
            logger.warning(f"加载上下文失败：{e}")
            context_messages = []

        # 更新状态
        redis_client.xadd(
            stream_key,
            create_message(
                type=MESSAGE_TYPE["started"],
                content=f"已加载 {len(context_messages)} 条消息，开始处理...",
            ),
            maxlen=1000,
        )

        # 2. 创建 Graph
        graph = create_chat_graph()

        # 3. 初始状态
        initial_state = {
            "messages": context_messages,
            "current_response": "",
            "session_id": session_id,
        }

        # 4. 流式执行 Graph 并监听 token
        response_text = ""
        token_count = 0

        async def run_graph_stream():
            nonlocal response_text, token_count

            async for event in graph.astream_events(initial_state, version="v2"):
                kind = event["event"]

                # 监听 LLM 的 token 输出
                if kind == "on_chat_model_stream":
                    token = event["data"]["chunk"].content
                    if token:
                        response_text += token
                        token_count += 1

                        logger.info(f"token: {token}")

                        # 写入 Redis Stream
                        redis_client.xadd(
                            stream_key,
                            create_message(
                                type=MESSAGE_TYPE["token"],
                                content=token,
                                token_count=token_count,
                            ),
                            maxlen=1000,
                        )

                # 监听节点完成
                elif kind == "on_chain_end" and event["name"] == "llm":
                    # 写入完成消息
                    redis_client.xadd(
                        stream_key,
                        create_message(
                            type=MESSAGE_TYPE["complete"],
                            content="Agent 完成",
                            response=response_text,
                            token_count=token_count,
                        ),
                        maxlen=1000,
                    )

        # 运行异步代码
        asyncio.run(run_graph_stream())

    except Exception as e:
        # 错误处理
        error_message = f"抱歉，发生错误：{str(e)}"
        logger.error(f"任务执行失败：{error_message}")
        redis_client.xadd(
            stream_key,
            create_message(
                type=MESSAGE_TYPE["error"],
                content=error_message,
            ),
            maxlen=1000,
        )
        response_text = error_message

    finally:
        redis_client.close()

    # 5. 保存助手消息到数据库
    try:
        assistant_message = Message(
            session_id=session_id,
            role="assistant",
            content=response_text,
            msg_type="text",
        )
        self.db.add(assistant_message)
        self.db.commit()
        logger.info(f"已保存助手消息到会话 {session_id}")
    except Exception as e:
        logger.warning(f"保存消息失败：{e}")

    # 返回最终结果
    return {
        "status": "success",
        "response": response_text,
        "token_count": token_count,
    }


def build_context_from_session_sync(session_id: str, db_session) -> list:
    """
    同步版本：从数据库会话中构建上下文消息历史

    Args:
        session_id: 会话 ID
        db_session: 数据库会话

    Returns:
        消息列表 [{"role": "user", "content": "..."}, ...]
    """
    from sqlalchemy import select

    # 查询该会话的历史消息
    query = (
        select(Message)
        .where(Message.session_id == session_id)
        .where(Message.is_deleted == False)
        .order_by(Message.created_at)
        .limit(20)  # 最多取最近 20 条
    )

    result = db_session.execute(query)
    messages = result.scalars().all()

    # 转换为 LLM 消息格式
    context_messages = []
    for msg in messages:
        context_messages.append({
            "role": msg.role,
            "content": msg.content,
        })

    return context_messages


@celery_app.task(base=ChatTask, bind=True)
def nonstream_chat_task(
    self,
    session_id: str,
    message: str,
    task_id: str,
) -> Dict[str, Any]:
    """
    非流式聊天任务

    Args:
        session_id: 会话 ID
        message: 用户消息
        task_id: 任务 ID

    Returns:
        聊天响应
    """
    # 调用流式任务但不流式返回
    result = stream_chat_task(
        session_id=session_id,
        message=message,
        task_id=task_id,
    )

    return result
