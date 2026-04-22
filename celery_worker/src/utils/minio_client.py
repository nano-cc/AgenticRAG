"""
MinIO 客户端工具
"""
from minio import Minio
from typing import Optional
import io

from ..core.config import worker_settings


def get_minio_client() -> Minio:
    """获取 MinIO 客户端"""
    return Minio(
        worker_settings.MINIO_ENDPOINT,
        access_key=worker_settings.MINIO_ACCESS_KEY,
        secret_key=worker_settings.MINIO_SECRET_KEY,
        secure=worker_settings.MINIO_USE_SSL,
    )


def ensure_bucket_exists(bucket_name: Optional[str] = None) -> None:
    """确保存储桶存在"""
    client = get_minio_client()
    bucket = bucket_name or worker_settings.MINIO_BUCKET
    
    if not client.bucket_exists(bucket):
        client.make_bucket(bucket)


def upload_file(
    file_data: bytes,
    object_name: str,
    bucket_name: Optional[str] = None,
    content_type: str = "application/octet-stream",
) -> str:
    """上传文件到 MinIO"""
    client = get_minio_client()
    bucket = bucket_name or worker_settings.MINIO_BUCKET
    
    ensure_bucket_exists(bucket)
    
    client.put_object(
        bucket,
        object_name,
        io.BytesIO(file_data),
        len(file_data),
        content_type=content_type,
    )
    
    return f"{bucket}/{object_name}"


def delete_file(
    object_name: str,
    bucket_name: Optional[str] = None,
) -> None:
    """删除 MinIO 中的文件"""
    client = get_minio_client()
    bucket = bucket_name or worker_settings.MINIO_BUCKET
    
    client.remove_object(bucket, object_name)
