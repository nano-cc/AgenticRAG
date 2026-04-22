"""
图片提取器 - 基于现有的 image_extractor.py
"""

import re
import os
from typing import List, Dict


class ImageExtractor:
    """
    从Markdown中提取图片和上下文
    """

    def __init__(self, md_file_path: str, config):
        self.md_file_path = md_file_path
        self.md_dir = os.path.dirname(md_file_path)
        self.md_lines = None
        self.images = []
        self.titles = []
        self.max_context_chars = config.IMAGE_CONTEXT_CHARS

    def load_markdown(self):
        """加载Markdown文件"""
        with open(self.md_file_path, "r", encoding="utf-8") as f:
            self.md_lines = f.readlines()
        return len(self.md_lines)

    def extract_all_titles(self):
        """提取所有标题及其行号"""
        for line_num, line in enumerate(self.md_lines, 1):
            line_stripped = line.strip()
            if line_stripped.startswith("#"):
                level = len(line_stripped) - len(line_stripped.lstrip("#"))
                title = line_stripped.lstrip("#").strip()
                self.titles.append(
                    {"line_number": line_num, "level": level, "title": title}
                )
        return self.titles

    def extract_all_images(self) -> List[Dict]:
        """提取所有图片"""
        img_pattern = r"!\[.*?\]\((images/.*?)\)"

        for line_num, line in enumerate(self.md_lines, 1):
            matches = re.findall(img_pattern, line)
            for match in matches:
                img_rel_path = match
                img_filename = img_rel_path.split("/")[-1]

                self.images.append(
                    {
                        "line_number": line_num,
                        "img_anchor_id": img_filename,
                        "img_path": img_rel_path,
                        "img_full_path": os.path.join(self.md_dir, img_rel_path),
                    }
                )

        return self.images

    def find_surrounding_titles(self, line_number: int) -> tuple:
        """找到图片前后的标题"""
        prev_title = None
        next_title = None

        for title in self.titles:
            if title["line_number"] < line_number:
                prev_title = title
            elif title["line_number"] >= line_number:
                next_title = title
                break

        return prev_title, next_title

    def extract_context(self, line_number: int) -> str:
        """提取图片上下文"""
        prev_title, next_title = self.find_surrounding_titles(line_number)

        start_line = 1
        end_line = len(self.md_lines)

        if prev_title:
            start_line = prev_title["line_number"]

            if next_title:
                if next_title["level"] <= prev_title["level"]:
                    end_line = next_title["line_number"] - 1
                else:
                    for title in self.titles:
                        if title["line_number"] > prev_title["line_number"]:
                            if title["level"] <= prev_title["level"]:
                                end_line = title["line_number"] - 1
                                break

        section_lines = self.md_lines[start_line - 1 : end_line]
        section_text = "".join(section_lines)

        if len(section_text) > self.max_context_chars:
            img_line_relative_pos = line_number - start_line

            text_before = "".join(section_lines[:img_line_relative_pos])
            text_after = "".join(section_lines[img_line_relative_pos + 1 :])

            before_context = (
                text_before[-1000:] if len(text_before) > 1000 else text_before
            )
            after_context = text_after[:1000] if len(text_after) > 1000 else text_after

            return before_context + after_context

        return section_text

    def extract_images_with_context(self) -> List[Dict]:
        """
        提取所有图片及其上下文

        Returns:
            [
                {
                    'img_anchor_id': str,
                    'img_path': str,
                    'img_full_path': str,
                    'context': str
                },
                ...
            ]
        """
        self.load_markdown()
        self.extract_all_titles()
        all_images = self.extract_all_images()

        for img in all_images:
            context = self.extract_context(img["line_number"])
            img["context"] = context

        return all_images
