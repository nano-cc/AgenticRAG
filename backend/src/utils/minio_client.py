"""
MinIO 客户端配置
"""
from minio import Minio
from typing import Optional
import io

from ..core.config import settings


def get_minio_client() -> Minio:
    """获取 MinIO 客户端"""
    return Minio(
        settings.MINIO_ENDPOINT,
        access_key=settings.MINIO_ACCESS_KEY,
        secret_key=settings.MINIO_SECRET_KEY,
        secure=settings.MINIO_USE_SSL,
    )


def ensure_bucket_exists(bucket_name: Optional[str] = None) -> None:
    """
    确保存储桶存在
    
    Args:
        bucket_name: 存储桶名称，默认使用配置中的桶
    """
    client = get_minio_client()
    bucket = bucket_name or settings.MINIO_BUCKET
    
    if not client.bucket_exists(bucket):
        client.make_bucket(bucket)


def upload_file(
    file_data: bytes,
    object_name: str,
    bucket_name: Optional[str] = None,
    content_type: str = "application/octet-stream",
) -> str:
    """
    上传文件到 MinIO
    
    Args:
        file_data: 文件数据
        object_name: 对象名称 (路径)
        bucket_name: 存储桶名称
        content_type: 内容类型
    
    Returns:
        对象路径
    """
    client = get_minio_client()
    bucket = bucket_name or settings.MINIO_BUCKET
    
    # 确保存储桶存在
    ensure_bucket_exists(bucket)
    
    # 上传文件
    client.put_object(
        bucket,
        object_name,
        io.BytesIO(file_data),
        len(file_data),
        content_type=content_type,
    )
    
    return f"{bucket}/{object_name}"


def download_file(
    object_name: str,
    bucket_name: Optional[str] = None,
) -> bytes:
    """
    从 MinIO 下载文件
    
    Args:
        object_name: 对象名称
        bucket_name: 存储桶名称
    
    Returns:
        文件数据
    """
    client = get_minio_client()
    bucket = bucket_name or settings.MINIO_BUCKET
    
    response = client.get_object(bucket, object_name)
    try:
        return response.read()
    finally:
        response.close()
        response.release_conn()


def delete_file(
    object_name: str,
    bucket_name: Optional[str] = None,
) -> None:
    """
    删除 MinIO 中的文件
    
    Args:
        object_name: 对象名称
        bucket_name: 存储桶名称
    """
    client = get_minio_client()
    bucket = bucket_name or settings.MINIO_BUCKET
    
    client.remove_object(bucket, object_name)


def get_presigned_url(
    object_name: str,
    bucket_name: Optional[str] = None,
    expires: int = 3600,
) -> str:
    """
    获取预签名 URL
    
    Args:
        object_name: 对象名称
        bucket_name: 存储桶名称
        expires: 过期时间 (秒)
    
    Returns:
        预签名 URL
    """
    client = get_minio_client()
    bucket = bucket_name or settings.MINIO_BUCKET
    
    from datetime import timedelta
    return client.presigned_get_object(
        bucket,
        object_name,
        expires=timedelta(seconds=expires),
    )
