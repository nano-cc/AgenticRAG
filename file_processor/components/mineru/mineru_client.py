"""
MinerU客户端 - Mock模式
"""

import shutil
import tempfile
from typing import Dict
import hashlib


class MinerUClient:
    """
    MinerU客户端（Mock模式）

    Mock逻辑：直接复制 /data/农药制剂与加工 目录到临时目录
    """

    def __init__(self, config):
        self.config = config
        self.mock_dir = config.MINERU_MOCK_DIR

    async def process_pdf(self, pdf_path: str) -> Dict:
        """
        Mock模式处理PDF

        Args:
            pdf_path: PDF文件路径

        Returns:
            {
                'success': bool,
                'md_path': str,           # markdown文件本地路径
                'images_dir': str,         # 图片目录本地路径
                'file_hash': str,          # 文件hash
                'temp_dir': str            # 临时目录（用于清理）
            }
        """
        try:
            file_hash = self._calculate_file_hash(pdf_path)

            temp_dir = tempfile.mkdtemp(prefix=f"file_processor_{file_hash}_")

            shutil.copytree(self.mock_dir, temp_dir, dirs_exist_ok=True)

            md_path = f"{temp_dir}/full.md"
            images_dir = f"{temp_dir}/images"

            return {
                "success": True,
                "md_path": md_path,
                "images_dir": images_dir,
                "file_hash": file_hash,
                "temp_dir": temp_dir,
            }
        except Exception as e:
            print(f"MinerU Mock处理失败: {e}")
            return {"success": False, "error": str(e)}

    def _calculate_file_hash(self, file_path: str) -> str:
        """计算文件hash"""
        sha256_hash = hashlib.sha256()
        with open(file_path, "rb") as f:
            for byte_block in iter(lambda: f.read(4096), b""):
                sha256_hash.update(byte_block)
        return sha256_hash.hexdigest()
