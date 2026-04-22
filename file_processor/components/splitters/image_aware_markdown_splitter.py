"""
Image-aware markdown splitter for chunking experiments.
"""

from __future__ import annotations

import os
import re
import uuid
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple


HEADER_PATTERN = re.compile(r"^(#{1,6})\s+(.+)$", re.MULTILINE)
IMAGE_PATTERN = re.compile(r"!\[[^\]]*\]\((images/[^)]+)\)")
TABLE_SEPARATOR_PATTERN = re.compile(r"^\s*\|?[\-: ]+\|[\-|:| ]*$")


@dataclass
class ProtectedRange:
    start: int
    end: int


class ImageAwareMarkdownSplitter:
    """
    1. Split markdown into heading-based sections.
    2. Split oversize sections into base fragments with protected cut points.
    3. Aggregate base fragments into parent chunks with a sliding window.
    4. Split each parent chunk into child chunks with protected cut points.
    """

    def __init__(
        self,
        parent_chunk_size: int,
        child_chunk_size: int,
        image_context_chars: int = 2000,
        parent_overlap: Optional[int] = None,
        child_overlap: Optional[int] = None,
    ):
        self.parent_chunk_size = parent_chunk_size
        self.child_chunk_size = child_chunk_size
        self.image_context_chars = image_context_chars
        self.parent_overlap = (
            parent_overlap if parent_overlap is not None else min(120, parent_chunk_size // 10)
        )
        self.child_overlap = (
            child_overlap if child_overlap is not None else min(60, child_chunk_size // 5)
        )

    def split(self, markdown_text: str, markdown_path: str, doc_id: str) -> Dict:
        raw_sections = self._split_sections(markdown_text)
        base_sections = self._build_base_sections(raw_sections)
        parent_chunks = self._build_parent_chunks(base_sections, doc_id)
        child_chunks = self._build_child_chunks(parent_chunks, doc_id)
        images, chunk_image, image_contexts = self._build_image_payloads(
            markdown_text=markdown_text,
            markdown_path=markdown_path,
            doc_id=doc_id,
            parent_chunks=parent_chunks,
        )
        return {
            "chunks": parent_chunks + child_chunks,
            "images": images,
            "chunk_image": chunk_image,
            "image_contexts": image_contexts,
        }

    def _split_sections(self, markdown_text: str) -> List[Dict]:
        matches = list(HEADER_PATTERN.finditer(markdown_text))
        if not matches:
            return [{"title": "", "content": markdown_text.strip()}] if markdown_text.strip() else []

        sections: List[Dict] = []
        for index, match in enumerate(matches):
            start = match.start()
            end = matches[index + 1].start() if index + 1 < len(matches) else len(markdown_text)
            sections.append(
                {
                    "title": match.group(2).strip(),
                    "content": markdown_text[start:end].strip(),
                }
            )
        return sections

    def _build_base_sections(self, sections: List[Dict]) -> List[Dict]:
        base_sections: List[Dict] = []
        base_index = 1

        for section in sections:
            for part_text in self._split_oversize_section(section["content"]):
                base_sections.append(
                    {
                        "base_section_id": f"base_section_{base_index:05d}",
                        "title": section["title"],
                        "content": part_text,
                        "char_len": len(part_text),
                        "image_anchor_ids": [
                            os.path.basename(match.group(1))
                            for match in IMAGE_PATTERN.finditer(part_text)
                        ],
                    }
                )
                base_index += 1

        return base_sections

    def _split_oversize_section(self, section_text: str) -> List[str]:
        section_text = section_text.strip()
        if not section_text:
            return []
        if len(section_text) <= self.parent_chunk_size:
            return [section_text]

        header, body = self._extract_header_and_body(section_text)
        if not body:
            return [section_text]

        first_budget = max(1, self.parent_chunk_size - len(header) - 2) if header else self.parent_chunk_size
        body_parts = self._split_text_with_safe_points(body, first_budget, self.parent_overlap)
        if not body_parts:
            return [section_text]

        parts = []
        first_part = f"{header}\n\n{body_parts[0]}".strip() if header else body_parts[0]
        parts.append(first_part)
        parts.extend(body_parts[1:])
        return parts

    def _build_parent_chunks(self, base_sections: List[Dict], doc_id: str) -> List[Dict]:
        parents: List[Dict] = []
        start = 0
        parent_index = 1

        while start < len(base_sections):
            current_sections: List[Dict] = []
            current_length = 0
            idx = start

            while idx < len(base_sections):
                section = base_sections[idx]
                addition = section["char_len"] + (2 if current_sections else 0)
                if current_sections and current_length + addition > self.parent_chunk_size:
                    break
                current_sections.append(section)
                current_length += addition
                idx += 1

            if not current_sections:
                current_sections.append(base_sections[idx])
                idx += 1

            parent_content = "\n\n".join(section["content"] for section in current_sections).strip()
            parents.append(
                {
                    "chunk_id": str(
                        uuid.uuid5(
                            uuid.NAMESPACE_URL,
                            f"{doc_id}:parent:{parent_index}:{parent_content[:300]}",
                        )
                    ),
                    "doc_id": doc_id,
                    "parent_chunk_id": None,
                    "chunk_level": 0,
                    "content": parent_content,
                    "embedding": None,
                }
            )
            parent_index += 1

            if idx >= len(base_sections):
                break
            start = idx - 1

        return parents

    def _build_child_chunks(self, parent_chunks: List[Dict], doc_id: str) -> List[Dict]:
        children: List[Dict] = []
        child_index = 1

        for parent in parent_chunks:
            child_parts = self._split_text_with_safe_points(
                parent["content"], self.child_chunk_size, self.child_overlap
            )
            for child_text in child_parts:
                children.append(
                    {
                        "chunk_id": str(
                            uuid.uuid5(
                                uuid.NAMESPACE_URL,
                                f"{doc_id}:child:{child_index}:{parent['chunk_id']}:{child_text[:300]}",
                            )
                        ),
                        "doc_id": doc_id,
                        "parent_chunk_id": parent["chunk_id"],
                        "chunk_level": 1,
                        "content": child_text,
                        "embedding": None,
                    }
                )
                child_index += 1

        return children

    def _split_text_with_safe_points(self, text: str, chunk_size: int, overlap: int) -> List[str]:
        text = text.strip()
        if not text:
            return []
        if len(text) <= chunk_size:
            return [text]

        protected = self._find_protected_ranges(text)
        parts: List[str] = []
        start = 0
        min_progress = max(1, chunk_size // 3)

        while start < len(text):
            desired_end = min(start + chunk_size, len(text))
            end = self._choose_safe_split_point(text, start, desired_end, protected, min_progress)
            if end <= start:
                end = min(len(text), start + chunk_size)

            part = text[start:end].strip()
            if part:
                parts.append(part)

            if end >= len(text):
                break

            next_start = max(start + min_progress, end - min(overlap, max(0, chunk_size - 1)))
            next_start = min(next_start, end)
            start = next_start

        return parts

    def _choose_safe_split_point(
        self,
        text: str,
        start: int,
        desired_end: int,
        protected: List[ProtectedRange],
        min_progress: int,
    ) -> int:
        protected_range = self._find_covering_range(desired_end, protected)
        if protected_range:
            before_point = self._find_nearest_natural_break(
                text, start, protected_range.start, min_progress, search_forward=False
            )
            after_point = self._find_nearest_natural_break(
                text, start, protected_range.end, min_progress, search_forward=True
            )
            candidates = [point for point in [before_point, after_point] if point and point - start >= min_progress]
            if candidates:
                return min(candidates, key=lambda point: abs(point - desired_end))
            return protected_range.end

        natural = self._find_nearest_natural_break(
            text, start, desired_end, min_progress, search_forward=True
        )
        return natural if natural is not None else desired_end

    def _find_nearest_natural_break(
        self,
        text: str,
        start: int,
        pivot: int,
        min_progress: int,
        search_forward: bool,
    ) -> Optional[int]:
        break_tokens = ["\n\n", "\n", "。", "！", "？", "；", "，", " "]
        candidates: List[int] = []

        for token in break_tokens:
            left = text.rfind(token, start + min_progress, pivot)
            if left != -1:
                candidates.append(left + len(token))

            if search_forward:
                right = text.find(token, pivot, min(len(text), pivot + 200))
                if right != -1 and right - start >= min_progress:
                    candidates.append(right + len(token))

        if not candidates:
            return None
        return min(candidates, key=lambda point: abs(point - pivot))

    def _extract_header_and_body(self, section_text: str) -> Tuple[str, str]:
        lines = section_text.splitlines()
        if not lines:
            return "", ""
        first_line = lines[0].strip()
        if HEADER_PATTERN.match(first_line):
            return first_line, "\n".join(lines[1:]).strip()
        return "", section_text

    def _find_covering_range(
        self, position: int, protected_ranges: List[ProtectedRange]
    ) -> Optional[ProtectedRange]:
        for protected in protected_ranges:
            if protected.start < position < protected.end:
                return protected
        return None

    def _find_protected_ranges(self, text: str) -> List[ProtectedRange]:
        ranges: List[ProtectedRange] = []
        ranges.extend(self._find_image_ranges(text))
        ranges.extend(self._find_html_table_ranges(text))
        ranges.extend(self._find_markdown_table_ranges(text))
        ranges.extend(self._find_formula_ranges(text))
        return self._merge_ranges(ranges)

    def _find_image_ranges(self, text: str) -> List[ProtectedRange]:
        return [ProtectedRange(match.start(), match.end()) for match in IMAGE_PATTERN.finditer(text)]

    def _find_html_table_ranges(self, text: str) -> List[ProtectedRange]:
        ranges: List[ProtectedRange] = []
        start = 0
        while True:
            left = text.find("<table", start)
            if left == -1:
                break
            right = text.find("</table>", left)
            if right == -1:
                break
            ranges.append(ProtectedRange(left, right + len("</table>")))
            start = right + len("</table>")
        return ranges

    def _find_markdown_table_ranges(self, text: str) -> List[ProtectedRange]:
        lines = text.splitlines(keepends=True)
        ranges: List[ProtectedRange] = []
        offset = 0
        i = 0

        while i < len(lines) - 1:
            current = lines[i].strip()
            next_line = lines[i + 1].strip()
            if "|" in current and TABLE_SEPARATOR_PATTERN.match(next_line):
                start = offset
                end = offset + len(lines[i]) + len(lines[i + 1])
                j = i + 2
                running = end
                while j < len(lines) and "|" in lines[j] and lines[j].strip():
                    end = running + len(lines[j])
                    running = end
                    j += 1
                ranges.append(ProtectedRange(start, end))
                while i < j:
                    offset += len(lines[i])
                    i += 1
                continue
            offset += len(lines[i])
            i += 1

        return ranges

    def _find_formula_ranges(self, text: str) -> List[ProtectedRange]:
        patterns = [
            re.compile(r"\$\$.*?\$\$", re.DOTALL),
            re.compile(r"\\\[.*?\\\]", re.DOTALL),
            re.compile(r"\\begin\{.*?\}.*?\\end\{.*?\}", re.DOTALL),
            re.compile(r"(?m)^\s*\$[^$\n]+\$\s*$"),
            re.compile(r"(?m)^\s*\\\([^)\n]+\\\)\s*$"),
        ]
        ranges: List[ProtectedRange] = []
        for pattern in patterns:
            for match in pattern.finditer(text):
                ranges.append(ProtectedRange(match.start(), match.end()))
        return ranges

    def _merge_ranges(self, ranges: List[ProtectedRange]) -> List[ProtectedRange]:
        if not ranges:
            return []
        ordered = sorted(ranges, key=lambda item: (item.start, item.end))
        merged = [ordered[0]]
        for current in ordered[1:]:
            last = merged[-1]
            if current.start <= last.end:
                last.end = max(last.end, current.end)
            else:
                merged.append(current)
        return merged

    def _build_image_payloads(
        self,
        markdown_text: str,
        markdown_path: str,
        doc_id: str,
        parent_chunks: List[Dict],
    ) -> Tuple[List[Dict], List[Dict], List[Dict]]:
        images: List[Dict] = []
        chunk_image: List[Dict] = []
        image_contexts: List[Dict] = []

        parent_owners: Dict[str, str] = {}
        for parent in parent_chunks:
            for match in IMAGE_PATTERN.finditer(parent["content"]):
                img_anchor_id = os.path.basename(match.group(1))
                parent_owners.setdefault(img_anchor_id, parent["chunk_id"])

        image_matches = list(IMAGE_PATTERN.finditer(markdown_text))
        image_order_by_parent: Dict[str, int] = {}

        for index, match in enumerate(image_matches, start=1):
            img_path = match.group(1)
            img_anchor_id = os.path.basename(img_path)
            parent_chunk_id = parent_owners.get(img_anchor_id)
            if not parent_chunk_id:
                continue

            image_id = str(uuid.uuid5(uuid.NAMESPACE_URL, f"{doc_id}:image:{img_anchor_id}"))
            line_number = self._find_line_number(markdown_text, img_anchor_id)
            context = self._extract_image_context(markdown_text, img_anchor_id)
            image_order = image_order_by_parent.get(parent_chunk_id, 0)

            images.append(
                {
                    "image_id": image_id,
                    "doc_id": doc_id,
                    "img_anchor_id": img_anchor_id,
                    "image_index": index,
                    "img_path": img_path,
                    "postfix": os.path.splitext(img_path)[1].lower(),
                    "line_number": line_number,
                    "summary": None,
                    "detail_desc": None,
                    "img_type": None,
                    "summary_vec": None,
                    "detail_vec": None,
                }
            )
            chunk_image.append(
                {
                    "id": len(chunk_image) + 1,
                    "doc_id": doc_id,
                    "chunk_id": parent_chunk_id,
                    "image_id": image_id,
                    "image_order": image_order,
                }
            )
            image_contexts.append(
                {
                    "img_anchor_id": img_anchor_id,
                    "img_path": img_path,
                    "line_number": line_number,
                    "context": context,
                    "parent_chunk_id": parent_chunk_id,
                }
            )
            image_order_by_parent[parent_chunk_id] = image_order + 1

        return images, chunk_image, image_contexts

    def _find_line_number(self, markdown_text: str, img_anchor_id: str) -> int:
        marker = f"images/{img_anchor_id}"
        pos = markdown_text.find(marker)
        if pos == -1:
            return -1
        return markdown_text.count("\n", 0, pos) + 1

    def _extract_image_context(self, markdown_text: str, img_anchor_id: str) -> str:
        marker = f"images/{img_anchor_id}"
        pos = markdown_text.find(marker)
        if pos == -1:
            return ""
        left = max(0, pos - self.image_context_chars // 2)
        right = min(len(markdown_text), pos + len(marker) + self.image_context_chars // 2)
        return markdown_text[left:right].strip()
