"""
Generate image-aware markdown chunk comparison artifacts.
"""

from __future__ import annotations

import json
from pathlib import Path
import sys
import uuid

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from file_processor.components.splitters.image_aware_markdown_splitter import (
    ImageAwareMarkdownSplitter,
)


INPUT_MD = Path(
    "/mnt/Data/projs/AgentProjs/bedtimenews-agent/data/农药制剂与加工/full.md"
)
OUTPUT_ROOT = INPUT_MD.parent / "chunk_compare"
CONFIGS = [
    {"name": "parent_1000_child_200", "parent_chunk_size": 1000, "child_chunk_size": 200},
    {"name": "parent_2000_child_400", "parent_chunk_size": 2000, "child_chunk_size": 400},
]


def _write_json(path: Path, payload) -> None:
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def _collect_oversize_chunks(chunks, parent_limit: int, child_limit: int):
    oversize = []
    for chunk in chunks:
        limit = parent_limit if chunk["chunk_level"] == 0 else child_limit
        actual = len(chunk["content"])
        if actual > limit:
            oversize.append(
                {
                    "chunk_id": chunk["chunk_id"],
                    "chunk_level": chunk["chunk_level"],
                    "parent_chunk_id": chunk["parent_chunk_id"],
                    "actual_length": actual,
                    "length_limit": limit,
                    "preview": chunk["content"][:200],
                }
            )
    return oversize


def main() -> None:
    markdown_text = INPUT_MD.read_text(encoding="utf-8")
    OUTPUT_ROOT.mkdir(parents=True, exist_ok=True)

    for config in CONFIGS:
        doc_id = str(uuid.uuid5(uuid.NAMESPACE_URL, f"{INPUT_MD}:{config['name']}"))
        splitter = ImageAwareMarkdownSplitter(
            parent_chunk_size=config["parent_chunk_size"],
            child_chunk_size=config["child_chunk_size"],
            image_context_chars=2000,
        )
        result = splitter.split(markdown_text, str(INPUT_MD), doc_id=doc_id)

        output_dir = OUTPUT_ROOT / config["name"]
        output_dir.mkdir(parents=True, exist_ok=True)
        for stale_file in output_dir.glob("*.json"):
            stale_file.unlink()

        chunks = [{k: v for k, v in chunk.items() if not k.startswith("_")} for chunk in result["chunks"]]
        oversize_chunks = _collect_oversize_chunks(
            chunks,
            parent_limit=config["parent_chunk_size"],
            child_limit=config["child_chunk_size"],
        )

        _write_json(output_dir / "chunks.json", chunks)
        _write_json(output_dir / "images.json", result["images"])
        _write_json(output_dir / "chunk_image.json", result["chunk_image"])
        _write_json(output_dir / "image_contexts.json", result["image_contexts"])
        _write_json(output_dir / "oversize_chunks.json", oversize_chunks)

        if oversize_chunks:
            print(
                f"[{config['name']}] oversize chunks: {len(oversize_chunks)}"
            )
            for item in oversize_chunks[:20]:
                print(
                    f"  chunk_id={item['chunk_id']} level={item['chunk_level']} "
                    f"len={item['actual_length']} limit={item['length_limit']} "
                    f"parent={item['parent_chunk_id']}"
                )
        else:
            print(f"[{config['name']}] no oversize chunks")


if __name__ == "__main__":
    main()
