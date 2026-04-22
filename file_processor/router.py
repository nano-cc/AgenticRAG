"""
文件处理路由器 - 只负责分发
"""

import uuid
from typing import Dict
from .config import FileProcessorConfig, settings


class FileRouter:
    """
    路由器 - 只负责分发文件到对应的处理链

    职责：
    1. 根据文件后缀路由到对应处理链
    2. 不做任何文件处理逻辑
    3. 不创建任何数据库记录
    """

    def __init__(self, config: FileProcessorConfig = None):
        self.config = config or settings
        self._register_pipelines()

    def _register_pipelines(self):
        """注册所有处理链"""
        from .pipelines.txt_pipeline import TxtPipeline
        from .pipelines.markdown_pipeline import MarkdownPipeline
        from .pipelines.docx_pipeline import DocxPipeline
        from .pipelines.image_pipeline import ImagePipeline
        from .pipelines.pdf_pipeline import PdfPipeline

        self.pipelines = {
            "txt": TxtPipeline(self.config),
            "md": MarkdownPipeline(self.config),
            "markdown": MarkdownPipeline(self.config),
            "docx": DocxPipeline(self.config),
            "pdf": PdfPipeline(self.config),
            "jpg": ImagePipeline(self.config),
            "jpeg": ImagePipeline(self.config),
            "png": ImagePipeline(self.config),
            "gif": ImagePipeline(self.config),
            "bmp": ImagePipeline(self.config),
        }

    async def route(
        self,
        file_path: str,
        file_postfix: str,
        doc_id: uuid.UUID,
        document_metadata: dict,
    ) -> Dict:
        """
        根据文件后缀路由到对应处理链

        Args:
            file_path: 本地文件路径
            file_postfix: 文件后缀（不带点）
            doc_id: 已存在的document_id
            document_metadata: 文档元数据 {
                'file_name': str,
                'file_hash': str,
                'file_path': str,
                'postfix': str
            }

        Returns:
            处理结果统计 {
                'success': bool,
                'chunks_count': int,
                'images_count': int,
                'errors': list
            }
        """
        pipeline = self._get_pipeline(file_postfix)

        if not pipeline:
            return {
                "success": False,
                "chunks_count": 0,
                "images_count": 0,
                "errors": [f"不支持的文件类型: {file_postfix}"],
            }

        return await pipeline.process(file_path, doc_id, document_metadata)

    def _get_pipeline(self, postfix: str):
        """获取对应的后处理链"""
        postfix_lower = postfix.lower()
        return self.pipelines.get(postfix_lower)
