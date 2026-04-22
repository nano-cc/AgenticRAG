"""
PDF处理链
"""

import uuid
import os
import fitz
from typing import Dict
from .base import BasePipeline
from ..components.mineru.mineru_client import MinerUClient
from ..components.storage.minio_storage import MinIOStorage
from ..utils.image_extractor import ImageExtractor
from ..utils.file_utils import cleanup_temp_directory


class PdfPipeline(BasePipeline):
    """
    PDF处理链（含电子版和扫描版）

    流程：
    1. 检测PDF类型（电子版/扫描版）
    2. 电子版 → 转图像 → 扫描版流程
    3. 扫描版：
       - MinerU Mock处理
       - 提取图片+上下文
       - VLM处理图片
       - 生成embedding
       - 上传MinIO
       - 保存PG+ES
       - 文本切片+embedding
       - 保存PG+ES
       - 清理临时文件
    """

    def __init__(self, config):
        super().__init__(config)
        self.mineru_client = MinerUClient(config)
        self.minio_storage = MinIOStorage(config)

    async def process(
        self, file_path: str, doc_id: uuid.UUID, document_metadata: dict
    ) -> Dict:
        """
        处理PDF文件
        """
        errors = []
        images_count = 0
        chunks_count = 0
        temp_dir = None

        try:
            pdf_type = self._detect_pdf_type(file_path)

            if pdf_type == "scanned":
                temp_dir = await self._process_scanned_pdf(
                    file_path, doc_id, document_metadata, errors
                )
            else:
                temp_pdf = self._convert_to_scanned_pdf(file_path)
                try:
                    temp_dir = await self._process_scanned_pdf(
                        temp_pdf, doc_id, document_metadata, errors
                    )
                finally:
                    os.remove(temp_pdf)

            if temp_dir:
                cleanup_temp_directory(temp_dir)

            return {
                "success": len(errors) == 0,
                "chunks_count": chunks_count,
                "images_count": images_count,
                "errors": errors,
            }

        except Exception as e:
            print(f"PDF处理失败: {e}")
            errors.append(str(e))
            if temp_dir:
                cleanup_temp_directory(temp_dir)
            return {
                "success": False,
                "chunks_count": chunks_count,
                "images_count": images_count,
                "errors": errors,
            }

    def _detect_pdf_type(self, pdf_path: str) -> str:
        """
        检测PDF类型

        简单策略：检查是否有可提取的文本
        """
        try:
            doc = fitz.open(pdf_path)

            text = doc.get_text()
            doc.close()

            if text.strip():
                return "digital"
            else:
                return "scanned"

        except Exception as e:
            print(f"检测PDF类型失败: {e}")
            return "scanned"

    def _convert_to_scanned_pdf(self, pdf_path: str) -> str:
        """
        将电子版PDF转换为扫描版PDF

        实现方式：每页转换为图像，再重新组合为PDF
        """
        import tempfile

        src_doc = fitz.open(pdf_path)
        temp_dir = tempfile.mkdtemp(prefix="pdf_to_image_")

        image_paths = []
        for page_num, page in enumerate(src_doc):
            pix = page.get_pixmap(matrix=fitz.Matrix(2, 2))
            img_path = os.path.join(temp_dir, f"page_{page_num}.png")
            pix.save(img_path)
            image_paths.append(img_path)

        src_doc.close()

        new_doc = fitz.open()
        for img_path in image_paths:
            new_page = new_doc.new_page()
            img_rect = fitz.Rect(0, 0, new_page.rect.width, new_page.rect.height)
            new_page.insert_image(img_rect, filename=img_path)

        temp_pdf = tempfile.NamedTemporaryFile(suffix=".pdf", delete=False)
        temp_pdf_path = temp_pdf.name
        temp_pdf.close()

        new_doc.save(temp_pdf_path)
        new_doc.close()

        import shutil

        shutil.rmtree(temp_dir)

        return temp_pdf_path

    async def _process_scanned_pdf(
        self, pdf_path: str, doc_id: uuid.UUID, document_metadata: dict, errors: list
    ) -> str:
        """
        处理扫描版PDF

        Returns:
            临时目录路径
        """
        result = await self.mineru_client.process_pdf(pdf_path)

        if not result.get("success"):
            raise Exception(f"MinerU处理失败: {result.get('error')}")

        md_path = result["md_path"]
        images_dir = result["images_dir"]
        file_hash = result["file_hash"]
        temp_dir = result["temp_dir"]

        with open(md_path, "r", encoding="utf-8") as f:
            md_content = f.read()

        extractor = ImageExtractor(md_path, self.config)
        images_info = extractor.extract_images_with_context()

        images_count = 0
        if images_info:
            vlm_results = await self._process_images_with_vlm(images_info)
            images_count = len(vlm_results)

            await self._upload_images_to_minio(
                images_info, vlm_results, file_hash, images_dir
            )

            await self._save_images_to_db(doc_id, vlm_results)

        await self._upload_markdown_to_minio(md_path, file_hash)

        chunk_ids = await self._process_text_chunks(
            md_content, doc_id, split_by_header=True
        )

        return temp_dir

    async def _process_images_with_vlm(self, images_info: list) -> list:
        """VLM处理图片并生成embedding"""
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

    async def _upload_images_to_minio(
        self, images_info: list, vlm_results: list, file_hash: str, images_dir: str
    ):
        """上传图片到MinIO并更新路径"""
        uploaded_files = await self.minio_storage.upload_images_batch(
            images_dir, file_hash
        )

        for img_data, img_info in zip(vlm_results, images_info):
            filename = img_info["img_anchor_id"]
            if filename in uploaded_files:
                img_data["img_path"] = uploaded_files[filename]

    async def _upload_markdown_to_minio(self, md_path: str, file_hash: str):
        """上传markdown到MinIO"""
        object_name = f"{file_hash}/markdown/full.md"
        await self.minio_storage.upload_file(md_path, object_name)

    async def _save_images_to_db(self, doc_id: uuid.UUID, images_data: list):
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
