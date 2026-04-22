"""
DOCX处理链
"""

import uuid
from typing import Dict
from .base import BasePipeline


class DocxPipeline(BasePipeline):
    """
    DOCX处理链（纯文本，无图片）

    流程：
    1. 解析docx
    2. 提取文本内容
    3. 字符切分
    4. 生成embedding
    5. 保存PostgreSQL
    6. 索引Elasticsearch
    """

    async def process(
        self, file_path: str, doc_id: uuid.UUID, document_metadata: dict
    ) -> Dict:
        """
        处理DOCX文件
        """
        try:
            text_content = await self._extract_text_from_docx(file_path)

            if not text_content:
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
            print(f"DOCX处理失败: {e}")
            return {
                "success": False,
                "chunks_count": 0,
                "images_count": 0,
                "errors": [str(e)],
            }

    async def _extract_text_from_docx(self, docx_path: str) -> str:
        """
        从DOCX提取文本内容

        使用python-docx库
        """
        try:
            from docx import Document

            doc = Document(docx_path)
            text_parts = []

            for paragraph in doc.paragraphs:
                text = paragraph.text.strip()
                if not text:
                    continue

                style_name = ""
                if paragraph.style and paragraph.style.name:
                    style_name = paragraph.style.name.lower()

                if style_name.startswith("heading"):
                    heading_level = "".join(ch for ch in style_name if ch.isdigit()) or "1"
                    text_parts.append(f"{'#' * int(heading_level)} {text}")
                else:
                    text_parts.append(text)

            for table in doc.tables:
                for row in table.rows:
                    row_text = " | ".join(cell.text.strip() for cell in row.cells)
                    if row_text.strip():
                        text_parts.append(row_text)

            return "\n".join(text_parts)

        except ImportError:
            raise RuntimeError("python-docx 未安装，无法处理 DOCX 文件")
        except Exception as e:
            raise RuntimeError(f"解析 DOCX 失败: {e}") from e
