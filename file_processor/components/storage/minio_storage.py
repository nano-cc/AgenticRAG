"""
MinIO存储服务
"""

import os
import io
from minio import Minio
from typing import Dict, List


class MinIOStorage:
    """
    MinIO存储服务

    职责：
    1. 上传文件到MinIO
    2. 批量上传图片
    """

    def __init__(self, config):
        self.config = config
        self.endpoint = config.MINIO_ENDPOINT
        self.access_key = config.MINIO_ACCESS_KEY
        self.secret_key = config.MINIO_SECRET_KEY
        self.bucket = config.MINIO_BUCKET
        self.use_ssl = config.MINIO_USE_SSL

        self._client = None

    def _get_client(self) -> Minio:
        """获取MinIO客户端"""
        if self._client is None:
            self._client = Minio(
                self.endpoint,
                access_key=self.access_key,
                secret_key=self.secret_key,
                secure=self.use_ssl,
            )
        return self._client

    def _ensure_bucket_exists(self):
        """确保存储桶存在"""
        client = self._get_client()
        if not client.bucket_exists(self.bucket):
            client.make_bucket(self.bucket)

    async def upload_file(self, file_path: str, object_name: str) -> str:
        """
        上传文件到MinIO

        Args:
            file_path: 本地文件路径
            object_name: MinIO对象名称

        Returns:
            MinIO对象路径: {bucket}/{object_name}
        """
        self._ensure_bucket_exists()
        client = self._get_client()

        with open(file_path, "rb") as f:
            file_data = f.read()

        content_type = self._get_content_type(file_path)

        client.put_object(
            self.bucket,
            object_name,
            io.BytesIO(file_data),
            len(file_data),
            content_type=content_type,
        )

        return f"{self.bucket}/{object_name}"

    async def upload_images_batch(
        self, images_dir: str, file_hash: str
    ) -> Dict[str, str]:
        """
        批量上传目录中的所有图片

        Args:
            images_dir: 图片目录本地路径
            file_hash: 文件hash

        Returns:
            {filename: minio_object_name}
        """
        self._ensure_bucket_exists()
        client = self._get_client()

        image_extensions = [".jpg", ".jpeg", ".png", ".gif", ".bmp"]
        uploaded_files = {}

        if not os.path.exists(images_dir):
            return uploaded_files

        for filename in os.listdir(images_dir):
            ext = os.path.splitext(filename)[1].lower()

            if ext not in image_extensions:
                continue

            local_path = os.path.join(images_dir, filename)
            object_name = f"{file_hash}/images/{filename}"

            minio_path = await self.upload_file(local_path, object_name)
            uploaded_files[filename] = minio_path

        return uploaded_files

    def _get_content_type(self, file_path: str) -> str:
        """根据文件扩展名获取content type"""
        ext = os.path.splitext(file_path)[1].lower()
        content_types = {
            ".md": "text/markdown",
            ".txt": "text/plain",
            ".jpg": "image/jpeg",
            ".jpeg": "image/jpeg",
            ".png": "image/png",
            ".gif": "image/gif",
            ".bmp": "image/bmp",
            ".pdf": "application/pdf",
        }
        return content_types.get(ext, "application/octet-stream")
