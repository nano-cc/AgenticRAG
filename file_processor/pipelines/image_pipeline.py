"""
图片处理链
"""

import uuid
import os
from typing import Dict
from .base import BasePipeline


class ImagePipeline(BasePipeline):
    """
    图片处理链

    流程：
    1. 读取图片文件
    2. VLM处理
    3. 生成embedding
    4. 上传MinIO
    5. 保存PostgreSQL
    6. 索引Elasticsearch
    """

    async def process(
        self, file_path: str, doc_id: uuid.UUID, document_metadata: dict
    ) -> Dict:
        """
        处理图片文件
        """
        try:
            from ..components.storage.minio_storage import MinIOStorage

            vlm_result = await self.vlm_wrapper.process_image_direct(file_path)

            if not vlm_result:
                raise Exception("VLM处理失败")

            file_hash = document_metadata.get("file_hash", "")
            filename = os.path.basename(file_path)

            minio_storage = MinIOStorage(self.config)
            object_name = f"{file_hash}/images/{filename}"
            minio_path = await minio_storage.upload_file(file_path, object_name)

            summary = vlm_result.get("summary", "")
            detail_desc = vlm_result.get("detail_desc", "")

            summary_vec = None
            detail_vec = None

            if summary:
                summary_vec = await self.embedding_service.get_embedding(summary)

            if detail_desc:
                detail_vec = await self.embedding_service.get_embedding(detail_desc)

            postfix = os.path.splitext(filename)[1].lower()

            image_data = [
                {
                    "img_anchor_id": filename,
                    "img_path": minio_path,
                    "summary": summary,
                    "detail_desc": detail_desc,
                    "context_text": "",
                    "img_type": vlm_result.get("img_type", ""),
                    "summary_vec": summary_vec,
                    "detail_vec": detail_vec,
                }
            ]

            await self.pg_storage.insert_images(doc_id, image_data)

            images_to_index = [
                {
                    "img_anchor_id": filename,
                    "doc_id": str(doc_id),
                    "summary": summary,
                    "detail_desc": detail_desc,
                    "context_text": "",
                    "img_type": vlm_result.get("img_type", ""),
                }
            ]

            await self.es_storage.bulk_index_images(images_to_index)

            return {"success": True, "chunks_count": 0, "images_count": 1, "errors": []}

        except Exception as e:
            print(f"图片处理失败: {e}")
            return {
                "success": False,
                "chunks_count": 0,
                "images_count": 0,
                "errors": [str(e)],
            }
