"""
文件工具类
"""

import shutil
import os
import tempfile
from typing import Optional


def cleanup_temp_directory(temp_dir: str):
    """
    清理临时目录

    Args:
        temp_dir: 临时目录路径
    """
    if temp_dir and os.path.exists(temp_dir):
        try:
            shutil.rmtree(temp_dir)
        except Exception as e:
            print(f"清理临时目录失败: {e}")


def cleanup_temp_file(temp_file: str):
    """
    清理临时文件

    Args:
        temp_file: 临时文件路径
    """
    if temp_file and os.path.exists(temp_file):
        try:
            os.remove(temp_file)
        except Exception as e:
            print(f"清理临时文件失败: {e}")


def read_text_file(file_path: str, encodings: Optional[list[str]] = None) -> str:
    """
    读取文本文件，支持常见编码回退。

    Args:
        file_path: 文件路径
        encodings: 可选编码列表

    Returns:
        文件文本内容
    """
    candidate_encodings = encodings or ["utf-8", "utf-8-sig", "gb18030", "gbk"]
    last_error = None

    for encoding in candidate_encodings:
        try:
            with open(file_path, "r", encoding=encoding) as f:
                return f.read()
        except UnicodeDecodeError as exc:
            last_error = exc

    if last_error:
        raise last_error

    with open(file_path, "r", encoding="utf-8") as f:
        return f.read()


def write_temp_file(file_name: str, file_bytes: bytes, suffix: Optional[str] = None) -> str:
    """
    将二进制内容写入临时文件并返回路径。
    """
    file_suffix = suffix or os.path.splitext(file_name)[1]
    temp_file = tempfile.NamedTemporaryFile(
        prefix="ingest_",
        suffix=file_suffix,
        delete=False,
    )
    try:
        temp_file.write(file_bytes)
        temp_file.flush()
    finally:
        temp_file.close()

    return temp_file.name
