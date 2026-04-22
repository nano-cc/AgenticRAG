"""
测试任务 - Backend 和 Celery Worker 共享

注意：
- Backend 只使用任务签名（用于序列化）
- Celery Worker 使用完整实现（用于执行）
- 结果由 Celery 自动存储到 Redis backend，不需要手动操作
"""
import time
from typing import Dict, Any
from .celery_app import celery_app


@celery_app.task(bind=True)
def test_celery_task(self, message: str, delay: int = 2) -> Dict[str, Any]:
    """
    Celery 测试任务 - 打字机式流式返回

    流程:
    1. 逐字更新任务状态（Celery 自动存储到 Redis backend）
    2. 模拟打字机效果
    3. 返回最终结果

    Args:
        message: 测试消息
        delay: 延迟秒数

    Returns:
        任务结果
    """
    # 要流式返回的文本
    text = "celery 和 backend 连 通 了"

    # 逐字更新状态（打字机效果）
    progress_text = ""
    total_chars = len(text)

    for i, char in enumerate(text):
        progress_text += char

        # 更新任务状态（Celery 会自动存储到 Redis backend）
        self.update_state(
            state='PROGRESS',
            meta={
                'status': 'streaming',
                'message': progress_text,
                'progress': int((i + 1) / total_chars * 100),
                'current_char': char,
                'total_chars': total_chars,
            }
        )

        # 模拟打字延迟
        time.sleep(delay / total_chars)

    # 返回最终结果
    return {
        'status': 'success',
        'message': f'Celery completed: {message}',
        'task_id': self.request.id,
        'delay': delay,
        'final_text': text,
    }
