import re
import json
import uuid
from typing import List, Dict, Tuple, Optional


class DocumentChunker:
    def __init__(
        self,
        md_file_path: str,
        parent_chunk_size: int = 1000,
        child_chunk_size: int = 200,
        overlap: int = 50,
    ):
        self.md_file_path = md_file_path
        self.parent_chunk_size = parent_chunk_size
        self.child_chunk_size = child_chunk_size
        self.overlap = overlap
        self.md_lines = None
        self.titles = []
        self.chunks = []

    def load_markdown(self):
        with open(self.md_file_path, "r", encoding="utf-8") as f:
            self.md_lines = f.readlines()
        return len(self.md_lines)

    def extract_all_titles(self):
        for line_num, line in enumerate(self.md_lines, 1):
            line_stripped = line.strip()
            if line_stripped.startswith("#"):
                level = len(line_stripped) - len(line_stripped.lstrip("#"))
                title = line_stripped.lstrip("#").strip()
                self.titles.append(
                    {
                        "line_number": line_num,
                        "level": level,
                        "title": title,
                        "full_line": line_stripped,
                    }
                )
        return self.titles

    def get_section_boundaries(self, title_index: int) -> Tuple[int, int]:
        start_line = self.titles[title_index]["line_number"]

        if title_index + 1 < len(self.titles):
            next_title = self.titles[title_index + 1]
            if next_title["level"] <= self.titles[title_index]["level"]:
                end_line = next_title["line_number"] - 1
            else:
                end_line = start_line
                for i in range(title_index + 1, len(self.titles)):
                    if self.titles[i]["level"] <= self.titles[title_index]["level"]:
                        end_line = self.titles[i]["line_number"] - 1
                        break
                else:
                    end_line = len(self.md_lines)
        else:
            end_line = len(self.md_lines)

        return start_line, end_line

    def split_into_chunks_by_titles(self) -> List[Dict]:
        chunks = []

        if not self.titles:
            full_text = "".join(self.md_lines)
            if len(full_text) > 0:
                chunks.append(
                    {
                        "start_line": 1,
                        "end_line": len(self.md_lines),
                        "content": full_text,
                        "title": "Root",
                    }
                )
            return chunks

        i = 0
        while i < len(self.titles):
            start_line, end_line = self.get_section_boundaries(i)
            section_lines = self.md_lines[start_line - 1 : end_line]
            content = "".join(section_lines)

            chunks.append(
                {
                    "start_line": start_line,
                    "end_line": end_line,
                    "content": content,
                    "title": self.titles[i]["title"],
                    "level": self.titles[i]["level"],
                }
            )

            if (
                i + 1 < len(self.titles)
                and self.titles[i + 1]["level"] > self.titles[i]["level"]
            ):
                i += 1
            else:
                i += 1

        return chunks

    def merge_small_chunks(self, chunks: List[Dict], target_size: int) -> List[Dict]:
        if not chunks:
            return chunks

        merged = []
        current_chunk = {
            "start_line": chunks[0]["start_line"],
            "end_line": chunks[0]["end_line"],
            "content": chunks[0]["content"],
            "title": chunks[0]["title"],
        }

        for chunk in chunks[1:]:
            merged_size = len(current_chunk["content"])

            if (
                merged_size < target_size * 0.5
                and merged_size + len(chunk["content"]) <= target_size + 500
            ):
                current_chunk["end_line"] = chunk["end_line"]
                current_chunk["content"] += chunk["content"]
                current_chunk["title"] = f"{current_chunk['title']} + {chunk['title']}"
            else:
                merged.append(current_chunk)
                current_chunk = {
                    "start_line": chunk["start_line"],
                    "end_line": chunk["end_line"],
                    "content": chunk["content"],
                    "title": chunk["title"],
                }

        merged.append(current_chunk)

        return merged

    def split_large_chunks(self, chunks: List[Dict], target_size: int) -> List[Dict]:
        result = []

        for chunk in chunks:
            if len(chunk["content"]) <= target_size + 500:
                result.append(chunk)
            else:
                split_chunks = self._split_by_size(chunk, target_size)
                result.extend(split_chunks)

        return result

    def _split_by_size(self, chunk: Dict, target_size: int) -> List[Dict]:
        content = chunk["content"]
        chunks = []

        if len(content) <= target_size:
            return [chunk]

        pos = 0
        chunk_num = 0

        while pos < len(content):
            end_pos = min(pos + target_size, len(content))

            if end_pos < len(content):
                newline_pos = content.rfind("\n", pos, end_pos)
                if newline_pos > pos + target_size * 0.5:
                    end_pos = newline_pos + 1

            sub_content = content[pos:end_pos]
            chunks.append(
                {
                    "start_line": chunk["start_line"] + chunk_num,
                    "end_line": chunk["start_line"] + chunk_num + 1,
                    "content": sub_content,
                    "title": f"{chunk['title']}_{chunk_num + 1}",
                }
            )

            pos = end_pos
            chunk_num += 1

        return chunks

    def create_child_chunks(self, parent_chunk: Dict) -> List[Dict]:
        content = parent_chunk["content"]
        child_chunks = []

        if len(content) <= self.child_chunk_size:
            return [
                {
                    "content": content,
                    "parent_id": parent_chunk["chunk_id"],
                    "chunk_level": 1,
                }
            ]

        pos = 0
        while pos < len(content):
            end_pos = min(pos + self.child_chunk_size, len(content))

            if end_pos < len(content):
                newline_pos = content.rfind("\n", pos, end_pos)
                if newline_pos > pos + self.child_chunk_size * 0.5:
                    end_pos = newline_pos + 1

            sub_content = content[pos:end_pos]
            child_chunks.append(
                {
                    "content": sub_content,
                    "parent_id": parent_chunk["chunk_id"],
                    "chunk_level": 1,
                }
            )

            pos = end_pos - self.overlap if end_pos < len(content) else end_pos

        return child_chunks

    def chunk_document(self) -> List[Dict]:
        self.load_markdown()
        self.extract_all_titles()

        print(f"Loaded {len(self.md_lines)} lines")
        print(f"Found {len(self.titles)} titles")

        chunks_by_title = self.split_into_chunks_by_titles()
        print(f"Split into {len(chunks_by_title)} chunks by title")

        merged_chunks = self.merge_small_chunks(chunks_by_title, self.parent_chunk_size)
        print(f"Merged into {len(merged_chunks)} chunks")

        final_parent_chunks = self.split_large_chunks(
            merged_chunks, self.parent_chunk_size
        )
        print(f"Final parent chunks: {len(final_parent_chunks)}")

        all_chunks = []

        for parent_chunk in final_parent_chunks:
            chunk_id = str(uuid.uuid4())

            parent_doc = {
                "chunk_id": chunk_id,
                "parent_id": None,
                "content": parent_chunk["content"],
                "embedding": None,
                "chunk_level": 0,
                "metadata": {
                    "title": parent_chunk["title"],
                    "start_line": parent_chunk["start_line"],
                    "end_line": parent_chunk["end_line"],
                    "content_length": len(parent_chunk["content"]),
                },
            }
            all_chunks.append(parent_doc)

            child_chunks = self.create_child_chunks(parent_doc)
            for child_chunk in child_chunks:
                child_doc = {
                    "chunk_id": str(uuid.uuid4()),
                    "parent_id": child_chunk["parent_id"],
                    "content": child_chunk["content"],
                    "embedding": None,
                    "chunk_level": 1,
                    "metadata": {"content_length": len(child_chunk["content"])},
                }
                all_chunks.append(child_doc)

        self.chunks = all_chunks
        print(
            f"Total chunks: {len(all_chunks)} (parent: {sum(1 for c in all_chunks if c['chunk_level'] == 0)}, child: {sum(1 for c in all_chunks if c['chunk_level'] == 1)})"
        )

        return all_chunks

    def save_to_json(self, output_path: str):
        data = {
            "metadata": {
                "total_chunks": len(self.chunks),
                "parent_chunks": sum(1 for c in self.chunks if c["chunk_level"] == 0),
                "child_chunks": sum(1 for c in self.chunks if c["chunk_level"] == 1),
                "parent_chunk_size": self.parent_chunk_size,
                "child_chunk_size": self.child_chunk_size,
                "overlap": self.overlap,
            },
            "chunks": self.chunks,
        }

        with open(output_path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

        print(f"Saved to {output_path}")


def main():
    md_file_path = (
        "/mnt/Data/projs/AgentProjs/bedtimenews-agent/data/农药制剂与加工/full.md"
    )
    output_path = "/mnt/Data/projs/AgentProjs/bedtimenews-agent/test/doc_chunks.json"

    chunker = DocumentChunker(
        md_file_path=md_file_path,
        parent_chunk_size=1000,
        child_chunk_size=200,
        overlap=50,
    )

    chunks = chunker.chunk_document()
    chunker.save_to_json(output_path)

    print("\nStatistics:")
    parent_chunks = [c for c in chunks if c["chunk_level"] == 0]
    child_chunks = [c for c in chunks if c["chunk_level"] == 1]

    if parent_chunks:
        parent_lengths = [len(c["content"]) for c in parent_chunks]
        print(f"Parent chunks: {len(parent_chunks)}")
        print(f"  Avg length: {sum(parent_lengths) / len(parent_lengths):.0f}")
        print(f"  Min length: {min(parent_lengths)}")
        print(f"  Max length: {max(parent_lengths)}")

    if child_chunks:
        child_lengths = [len(c["content"]) for c in child_chunks]
        print(f"Child chunks: {len(child_chunks)}")
        print(f"  Avg length: {sum(child_lengths) / len(child_lengths):.0f}")
        print(f"  Min length: {min(child_lengths)}")
        print(f"  Max length: {max(child_lengths)}")

    print("\nFirst parent chunk preview:")
    if parent_chunks:
        print(parent_chunks[0]["content"][:200] + "...")

    print("\nFirst child chunk preview:")
    if child_chunks:
        print(child_chunks[0]["content"][:200] + "...")


if __name__ == "__main__":
    main()
