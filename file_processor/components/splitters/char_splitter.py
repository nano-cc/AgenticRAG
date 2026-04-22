"""
字符切片器 - 按固定字符数切分文本
"""

from typing import List, Dict


class CharSplitter:
    """
    字符切片器 - 按固定字符数切分，支持重叠
    """

    def __init__(self, config):
        self.chunk_size = config.TXT_CHUNK_SIZE
        self.overlap = config.TXT_CHUNK_OVERLAP

    def split(self, text: str) -> List[Dict]:
        """
        按字符数切分文本，生成父子索引结构

        Args:
            text: 文本内容

        Returns:
            父子索引结构
            [
                {
                    'level': 0,  # 父文档
                    'content': str,
                    'children': None
                },
                {
                    'level': 1,  # 子文档
                    'content': str,
                    'parent_id': None  # 需要后续填充
                },
                ...
            ]
        """
        if not text or len(text) == 0:
            return []

        chunks = []
        text_len = len(text)
        start = 0

        while start < text_len:
            end = min(start + self.chunk_size, text_len)
            chunk_text = text[start:end]

            chunks.append(
                {
                    "level": 1,  # 子文档
                    "content": chunk_text,
                    "parent_id": None,  # 后续填充
                }
            )

            start = end - self.overlap
            if start < 0:
                start = end

        return chunks
