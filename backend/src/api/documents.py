"""
文档管理接口
"""

from fastapi import APIRouter, Depends, HTTPException, status, UploadFile, File, Form
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from typing import List, Optional
from uuid import UUID, uuid4
from pydantic import BaseModel
import hashlib
import logging

from ..core.database import get_db
from ..models.document import Document
from ..utils.minio_client import upload_file, ensure_bucket_exists
from ..core.config import settings

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/documents", tags=["Documents"])


class DocumentResponse(BaseModel):
    """文档响应"""

    doc_id: UUID
    file_name: str
    file_hash: str
    file_path: str
    parsed_path: Optional[str]
    postfix: str
    created_at: str

    class Config:
        from_attributes = True


@router.post("/upload", response_model=DocumentResponse)
async def upload_document(
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
):
    """
    上传文档

    支持格式：pdf, docx, txt, md, 图片等

    Args:
        file: 上传的文件
        db: 数据库会话

    Returns:
        文档信息
    """
    # 1. 验证文件类型
    allowed_extensions = [
        ".pdf",
        ".docx",
        ".txt",
        ".md",
        ".png",
        ".jpg",
        ".jpeg",
        ".gif",
    ]
    file_name = file.filename
    if not file_name:
        raise HTTPException(status_code=400, detail="文件名不能为空")

    postfix = ""
    for ext in allowed_extensions:
        if file_name.lower().endswith(ext):
            postfix = ext
            break

    if not postfix:
        raise HTTPException(
            status_code=400,
            detail=f"不支持的文件类型，仅支持: {', '.join(allowed_extensions)}",
        )

    # 2. 读取文件内容并计算 hash
    file_content = await file.read()
    file_hash = hashlib.sha256(file_content).hexdigest()

    # 3. 检查文件是否已存在
    query = select(Document).where(Document.file_hash == file_hash)
    result = await db.execute(query)
    existing_doc = result.scalar_one_or_none()

    if existing_doc:
        return DocumentResponse.model_validate(existing_doc)

    # 4. 保存到 MinIO
    ensure_bucket_exists()

    # MinIO 路径: {file_hash}/origin/origin.{postfix}
    minio_object_name = f"{file_hash}/origin/origin{postfix}"

    # 获取 Content-Type
    content_type = "application/octet-stream"
    if postfix == ".pdf":
        content_type = "application/pdf"
    elif postfix == ".txt":
        content_type = "text/plain"
    elif postfix == ".md":
        content_type = "text/markdown"
    elif postfix in [".png", ".jpg", ".jpeg", ".gif"]:
        content_type = f"image/{postfix[1:]}"

    minio_path = file_path = upload_file(
        file_data=file_content,
        object_name=minio_object_name,
        content_type=content_type,
    )

    # 5. 创建数据库记录
    new_doc = Document(
        doc_id=uuid4(),
        file_name=file_name,
        file_hash=file_hash,
        file_path=minio_path,
        parsed_path=None,
        postfix=postfix[1:],  # 去掉点号
    )

    db.add(new_doc)
    await db.commit()
    await db.refresh(new_doc)

    # 6. 触发 Celery 异步处理任务
    from tasks.celery_app import celery_app
    from tasks.ingest_tasks import process_document_task

    # 提交任务
    task = process_document_task.apply_async(
        kwargs={
            "doc_id": str(new_doc.doc_id),
            "minio_path": minio_path,
            "file_name": file_name,
            "file_hash": file_hash,
            "postfix": postfix[1:],
        }
    )

    print(f"文档处理任务已提交: {task.id}, doc_id: {new_doc.doc_id}")

    return DocumentResponse.model_validate(new_doc)


@router.get("", response_model=List[DocumentResponse])
async def list_documents(
    skip: int = 0,
    limit: int = 20,
    db: AsyncSession = Depends(get_db),
) -> List:
    """
    获取文档列表

    Args:
        skip: 跳过数量
        limit: 返回数量限制
        db: 数据库会话

    Returns:
        文档列表
    """
    query = (
        select(Document).order_by(
            Document.created_at.desc()).offset(skip).limit(limit)
    )
    result = await db.execute(query)
    documents = result.scalars().all()

    return [DocumentResponse.model_validate(doc) for doc in documents]


@router.get("/{doc_id}", response_model=DocumentResponse)
async def get_document(
    doc_id: UUID,
    db: AsyncSession = Depends(get_db),
):
    """
    获取文档详情

    Args:
        doc_id: 文档 ID
        db: 数据库会话

    Returns:
        文档详情
    """
    query = select(Document).where(Document.doc_id == doc_id)
    result = await db.execute(query)
    document = result.scalar_one_or_none()

    if not document:
        raise HTTPException(status_code=404, detail="文档不存在")

    return DocumentResponse.model_validate(document)


@router.delete("/{doc_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_document(
    doc_id: UUID,
    db: AsyncSession = Depends(get_db),
) -> None:
    """
    删除文档

    Args:
        doc_id: 文档 ID
        db: 数据库会话
    """
    # 1. 查询文档
    query = select(Document).where(Document.doc_id == doc_id)
    result = await db.execute(query)
    document = result.scalar_one_or_none()

    if not document:
        raise HTTPException(status_code=404, detail="文档不存在")

    # 2. 从 MinIO 删除文件
    try:
        from ..utils.minio_client import delete_file, get_minio_client

        client = get_minio_client()

        # 解析 MinIO 路径: bucket_name/object_name
        minio_path = document.file_path
        if "/" in minio_path:
            bucket_name, object_name = minio_path.split("/", 1)
        else:
            bucket_name = settings.MINIO_BUCKET
            object_name = minio_path

        # 删除文件
        try:
            client.remove_object(bucket_name, object_name)
            print(f"已删除 MinIO 文件: {minio_path}")
        except Exception as e:
            print(f"删除 MinIO 文文件失败: {e}")

    except Exception as e:
        print(f"MinIO 操作失败: {e}")

    # 3. 删除数据库记录 (级联删除 chunks 和 images)
    await db.delete(document)
    await db.commit()


@router.get("/{doc_id}/chunks")
async def get_document_chunks(
    doc_id: UUID,
    db: AsyncSession = Depends(get_db),
):
    """
    获取文档分块列表

    Args:
        doc_id: 文档 ID

        db: 数据库会话

    Returns:
        分块列表
    """
    from ..models.doc_chunk import DocChunk

    query = (
        select(DocChunk).where(DocChunk.doc_id ==
                               doc_id).order_by(DocChunk.chunk_id)
    )
    result = await db.execute(query)
    chunks = result.scalars().all()

    return [
        {
            "chunk_id": str(chunk.chunk_id),
            "doc_id": str(chunk.doc_id),
            "parent_id": str(chunk.parent_id) if chunk.parent_id else None,
            "content": chunk.content,
            "chunk_level": chunk.chunk_level,
            "has_embedding": chunk.embedding is not None,
        }
        for chunk in chunks
    ]


@router.get("/{doc_id}/images")
async def get_document_images(
    doc_id: UUID,
    db: AsyncSession = Depends(get_db),
):
    """
    获取文档图片列表

    Args:
        doc_id: 文档 ID
        db: 数据库会话

    Returns:
        图片列表
    """
    from ..models.doc_image import DocImage

    query = (
        select(DocImage)
        .where(DocImage.doc_id == doc_id)
        .order_by(DocImage.img_anchor_id)
    )
    result = await db.execute(query)
    images = result.scalars().all()

    return [
        {
            "img_anchor_id": image.img_anchor_id,
            "doc_id": str(image.doc_id),
            "img_path": image.img_path,
            "summary": image.summary,
            "detail_desc": image.detail_desc,
            "context_text": image.context_text,
            "img_type": image.img_type,
            "postfix": image.postfix,
            "has_embedding": image.summary_vec is not None
            or image.detail_vec is not None,
        }
        for image in images
    ]
