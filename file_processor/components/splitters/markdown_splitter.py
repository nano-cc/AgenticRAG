"""
Markdown切片器 - 按标题层级切分，再按字符数二次切分
"""

import re
from typing import List, Dict


class MarkdownSplitter:
    """
    Markdown切片器

    1. 先按任意级标题切出基础 section
    2. 过大的 section 再切成更小的基础块，并保留标题
    3. 使用滑动窗口将多个基础块组合成父块
    4. 再将父块按字符数切成子块
    """

    def __init__(self, config):
        self.header_levels = config.MD_HEADER_LEVELS
        self.max_chunk_size = config.MD_MAX_CHUNK_SIZE
        self.small_chunk_size = max(1, self.max_chunk_size // 2)
        self.overlap = 100

    def split(self, text: str) -> List[Dict]:
        """
        切分Markdown文本，生成父子索引结构

        Args:
            text: Markdown文本内容

        Returns:
            父子索引结构
            [
                {
                    'level': 0,  # 父文档（标题层级）
                    'content': str,
                    'children': [子文档列表]
                },
                ...
            ]
        """
        if not text or len(text) == 0:
            return []

        sections = self._split_by_headers(text)
        base_blocks = self._build_base_blocks(sections)
        parent_contents = self._build_parent_chunks(base_blocks)

        chunks = []
        for parent_content in parent_contents:
            chunks.append(
                {
                    "level": 0,
                    "content": parent_content,
                    "children": self._split_parent_to_children(parent_content),
                }
            )

        return chunks

    def _split_by_headers(self, text: str) -> List[Dict]:
        """
        按标题切分基础 section。

        遇到任意级标题都会开启一个新 section。
        配置中的 header_levels 不再用于“是否切 section”，
        而是作为后续语义兼容保留。

        Returns:
            [{'header': str, 'level': int, 'header_line': str, 'content': str}, ...]
        """
        lines = text.split("\n")
        sections = []
        current_section = {
            "header": "",
            "level": 0,
            "header_line": "",
            "content_lines": [],
        }

        for line in lines:
            header_match = re.match(r"^(#{1,6})\s+(.+)$", line)

            if header_match:
                hashes = header_match.group(1)
                header_text = header_match.group(2)
                level = len(hashes)

                if current_section["content_lines"]:
                    current_section["content"] = "\n".join(
                        current_section["content_lines"]
                    )
                    sections.append(current_section)

                current_section = {
                    "header": header_text,
                    "level": level,
                    "header_line": line,
                    "content_lines": [line],
                }
                continue

            current_section["content_lines"].append(line)

        if current_section["content_lines"]:
            current_section["content"] = "\n".join(current_section["content_lines"])
            sections.append(current_section)

        return sections

    def _build_base_blocks(self, sections: List[Dict]) -> List[str]:
        """
        将 section 转成基础块。

        规则：
        1. 每个 section 默认是一个基础块
        2. 如果 section 太大，则按字符切分成多个更小的基础块
        3. 被切开的基础块都保留原 section 的标题
        """
        blocks: List[str] = []

        for section in sections:
            section_content = section["content"].strip()
            if not section_content:
                continue

            if len(section_content) <= self.small_chunk_size:
                blocks.append(section_content)
                continue

            blocks.extend(self._split_large_section(section))

        return blocks

    def _split_large_section(self, section: Dict) -> List[str]:
        """
        切分过大的 section，并在每个分块前保留标题。
        """
        header_line = section.get("header_line", "").strip()
        content = section["content"].strip()

        if not header_line:
            return self._split_text_with_overlap(content, self.small_chunk_size)

        body = content[len(header_line):].lstrip("\n")
        if not body:
            return [header_line]

        available_size = max(1, self.small_chunk_size - len(header_line) - 1)
        body_parts = self._split_text_with_overlap(body, available_size)

        return [
            f"{header_line}\n{part}".strip()
            for part in body_parts
            if part.strip()
        ]

    def _build_parent_chunks(self, base_blocks: List[str]) -> List[str]:
        """
        使用滑动窗口将基础块组合为父块。

        规则：
        1. 按顺序尽可能多收集基础块
        2. 如果再加入一个基础块会超过 max_chunk_size，则舍弃该基础块
        3. 下一窗口从当前窗口“最后一个基础块”重新开始
        """
        if not base_blocks:
            return []

        parents: List[str] = []
        start_idx = 0

        while start_idx < len(base_blocks):
            current_blocks: List[str] = []
            idx = start_idx

            while idx < len(base_blocks):
                candidate_blocks = current_blocks + [base_blocks[idx]]
                candidate_text = "\n\n".join(candidate_blocks).strip()

                if len(candidate_text) <= self.max_chunk_size or not current_blocks:
                    current_blocks.append(base_blocks[idx])
                    idx += 1
                    continue

                break

            parent_text = "\n\n".join(current_blocks).strip()
            if parent_text:
                parents.append(parent_text)

            if idx >= len(base_blocks):
                break

            if current_blocks:
                start_idx = idx - 1
            else:
                start_idx += 1

        return parents

    def _split_parent_to_children(self, text: str) -> List[Dict]:
        """
        父块再按字符数切分为子块。
        """
        child_texts = self._split_text_with_overlap(text, self.small_chunk_size)
        return [{"level": 1, "content": child_text} for child_text in child_texts]

    def _split_text_with_overlap(self, text: str, chunk_size: int) -> List[str]:
        """
        通用字符切分，带 overlap。
        """
        if not text:
            return []

        chunks: List[str] = []
        text_len = len(text)
        overlap = min(self.overlap, max(0, chunk_size - 1))

        start = 0
        while start < text_len:
            end = min(start + chunk_size, text_len)
            chunk_text = text[start:end].strip()
            if chunk_text:
                chunks.append(chunk_text)

            if end >= text_len:
                break
            start = end - overlap

        return chunks
