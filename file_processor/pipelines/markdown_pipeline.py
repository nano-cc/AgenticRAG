"""
Markdown处理链
"""

import uuid
from typing import Dict, List
from .base import BasePipeline
from ..utils.image_extractor import ImageExtractor
from ..utils.file_utils import read_text_file


class MarkdownPipeline(BasePipeline):
    """
    Markdown处理链

    流程：
    1. 读取markdown内容
    2. 提取图片+上下文
    3. VLM处理图片
    4. 生成图片embedding
    5. 保存images到PG+ES
    6. 标题+字符切分文本
    7. 生成文本embedding
    8. 保存chunks到PG+ES
    """

    async def process(
        self, file_path: str, doc_id: uuid.UUID, document_metadata: dict
    ) -> Dict:
        """
        处理Markdown文件
        """
        errors = []
        images_count = 0
        chunks_count = 0

        try:
            md_content = read_text_file(file_path)

            extractor = ImageExtractor(file_path, self.config)
            images_info = extractor.extract_images_with_context()

            if images_info:
                vlm_results = await self._process_images_with_vlm(images_info)
                images_count = len(vlm_results)

                await self._save_images_to_db(doc_id, vlm_results, document_metadata)

            chunks = await self._process_text_chunks(
                md_content, doc_id, split_by_header=True
            )
            chunks_count = len(chunks)
            await self._index_chunks_to_es(doc_id, chunks)

            return {
                "success": True,
                "chunks_count": chunks_count,
                "images_count": images_count,
                "errors": errors,
            }

        except Exception as e:
            print(f"Markdown处理失败: {e}")
            errors.append(str(e))
            return {
                "success": False,
                "chunks_count": chunks_count,
                "images_count": images_count,
                "errors": errors,
            }

    async def _process_images_with_vlm(self, images_info: List[Dict]) -> List[Dict]:
        """
        VLM处理图片并生成embedding

        Returns:
            [
                {
                    'img_anchor_id': str,
                    'img_path': str,
                    'summary': str,
                    'detail_desc': str,
                    'context_text': str,
                    'img_type': str,
                    'summary_vec': List[float],
                    'detail_vec': List[float]
                },
                ...
            ]
        """
        vlm_inputs = [
            {"path": img["img_full_path"], "context": img.get("context")}
            for img in images_info
        ]

        vlm_results = await self.vlm_wrapper.process_batch(vlm_inputs)

        processed_images = []
        for img_info, vlm_result in zip(images_info, vlm_results):
            if not vlm_result:
                continue

            image_data = {
                "img_anchor_id": img_info["img_anchor_id"],
                "img_path": img_info["img_path"],
                "summary": vlm_result.get("summary"),
                "detail_desc": vlm_result.get("detail_desc"),
                "context_text": img_info.get("context", ""),
                "img_type": vlm_result.get("img_type"),
                "summary_vec": None,
                "detail_vec": None,
            }

            summary = vlm_result.get("summary", "")
            detail_desc = vlm_result.get("detail_desc", "")

            if summary:
                image_data["summary_vec"] = await self.embedding_service.get_embedding(
                    summary
                )

            if detail_desc:
                image_data["detail_vec"] = await self.embedding_service.get_embedding(
                    detail_desc
                )

            processed_images.append(image_data)

        return processed_images

    async def _save_images_to_db(
        self, doc_id: uuid.UUID, images_data: List[Dict], document_metadata: dict
    ):
        """保存images到PG+ES"""
        await self.pg_storage.insert_images(doc_id, images_data)

        images_to_index = [
            {
                "img_anchor_id": img["img_anchor_id"],
                "doc_id": str(doc_id),
                "summary": img.get("summary", ""),
                "detail_desc": img.get("detail_desc", ""),
                "context_text": img.get("context_text", ""),
                "img_type": img.get("img_type", ""),
            }
            for img in images_data
        ]

        await self.es_storage.bulk_index_images(images_to_index)
