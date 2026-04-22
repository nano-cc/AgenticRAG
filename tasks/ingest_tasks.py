"""
文档处理任务 - Backend 和 Celery Worker 共享

注意：
- Backend 只使用任务签名（用于序列化）
- Celery Worker 使用完整实现（用于执行）
"""

import asyncio
from uuid import UUID
from typing import Dict, Any

from .celery_app import celery_app
from backend.src.utils.minio_client import download_file
from file_processor import FileRouter
from file_processor.utils.file_utils import cleanup_temp_file, write_temp_file


def _split_minio_path(minio_path: str) -> tuple[str, str | None]:
    """
    解析 MinIO 路径，兼容 bucket/object 和 object 两种格式。
    """
    if "/" not in minio_path:
        return minio_path, None

    bucket_name, object_name = minio_path.split("/", 1)
    return object_name, bucket_name


async def _process_document_async(
    doc_id: str,
    minio_path: str,
    file_name: str,
    file_hash: str,
    postfix: str,
) -> Dict[str, Any]:
    object_name, bucket_name = _split_minio_path(minio_path)
    file_bytes = download_file(object_name=object_name, bucket_name=bucket_name)

    temp_file_path = write_temp_file(file_name=file_name, file_bytes=file_bytes)
    try:
        router = FileRouter()
        return await router.route(
            file_path=temp_file_path,
            file_postfix=postfix,
            doc_id=UUID(doc_id),
            document_metadata={
                "file_name": file_name,
                "file_hash": file_hash,
                "file_path": minio_path,
                "postfix": postfix,
            },
        )
    finally:
        cleanup_temp_file(temp_file_path)


@celery_app.task(bind=True)
def process_document_task(self, doc_id, minio_path, file_name, file_hash, postfix):
    """
    文档处理任务

    处理流程：
    1. 从 MinIO 下载原始文件
    2. 调用 MinerU 解析文档，生成 Markdown
    3. 提取图片，处理图片（VLM 生成描述）
    4. 保存 Markdown 和图片到 MinIO
    5. 对 Markdown 进行分块
    6. 生成嵌入向量并保存到数据库
    7. 索引到 Elasticsearch

    Args:
        doc_id: 文档 ID
        minio_path: MinIO 中的文件路径
        file_name: 文件名
        file_hash: 文件 hash
        postfix: 文件后缀

    Returns:
        处理结果
    """
    try:
        self.update_state(
            state="PROGRESS",
            meta={"stage": "downloading", "doc_id": doc_id, "file_name": file_name},
        )

        result = asyncio.run(
            _process_document_async(
                doc_id=doc_id,
                minio_path=minio_path,
                file_name=file_name,
                file_hash=file_hash,
                postfix=postfix,
            )
        )

        self.update_state(
            state="PROGRESS",
            meta={"stage": "finished", "doc_id": doc_id, "result": result},
        )

        return {
            "status": "success" if result.get("success") else "failure",
            "doc_id": doc_id,
            "file_name": file_name,
            "result": result,
        }
    except Exception as exc:
        self.update_state(
            state="FAILURE",
            meta={"stage": "failed", "doc_id": doc_id, "error": str(exc)},
        )
        raise


@celery_app.task(bind=True)
def process_image_task(self, img_path, doc_id, img_anchor_id):
    """
    图片处理任务

    处理流程：
    1. 从 MinIO 下载图片
    2. 调用 VLM 生成图片描述（summary + detail_desc）
    3. 生成嵌入向量
    4. 更新数据库
    5. 索引到 Elasticsearch

    Args:
        img_path: 图片路径
        doc_id: 文档 ID
        img_anchor_id: 图片锚点 ID

    Returns:
        处理结果
    """
    # TODO: 实现图片处理逻辑
    return {
        "status": "success",
        "message": "TODO: 实现图片处理逻辑",
        "img_anchor_id": img_anchor_id,
    }


@celery_app.task(bind=True)
def chunk_document_task(self, doc_id, markdown_content):
    """
    文档分块任务

    处理流程：
    1. 对 Markdown 内容进行语义分块
    2. 生成父子文档结构
    3. 为子文档生成嵌入向量
    4. 保存到数据库
    5. 索引到 Elasticsearch

    Args:
        doc_id: 文档 ID
        markdown_content: Markdown 内容

    Returns:
        处理结果
    """
    # TODO: 实现文档分块逻辑
    return {
        "status": "success",
        "message": "TODO: 实现文档分块逻辑",
        "doc_id": doc_id,
    }
