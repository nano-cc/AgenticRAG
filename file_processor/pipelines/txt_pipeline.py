"""
TXT处理链
"""

import uuid
from typing import Dict
from .base import BasePipeline
from ..utils.file_utils import read_text_file


class TxtPipeline(BasePipeline):
    """
    TXT处理链

    流程：
    1. 读取txt文件内容
    2. 字符切分
    3. 生成embedding
    4. 保存PostgreSQL
    5. 索引Elasticsearch
    """

    async def process(
        self, file_path: str, doc_id: uuid.UUID, document_metadata: dict
    ) -> Dict:
        """
        处理TXT文件
        """
        try:
            text_content = read_text_file(file_path)

            if not text_content.strip():
                return {
                    "success": True,
                    "chunks_count": 0,
                    "images_count": 0,
                    "errors": [],
                }

            chunks = await self._process_text_chunks(
                text_content, doc_id, split_by_header=False
            )
            await self._index_chunks_to_es(doc_id, chunks)

            return {
                "success": True,
                "chunks_count": len(chunks),
                "images_count": 0,
                "errors": [],
            }

        except Exception as e:
            print(f"TXT处理失败: {e}")
            return {
                "success": False,
                "chunks_count": 0,
                "images_count": 0,
                "errors": [str(e)],
            }
