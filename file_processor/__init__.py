"""
文件处理模块 - 入口
"""

from .router import FileRouter
from .config import FileProcessorConfig, settings

__all__ = ["FileRouter", "FileProcessorConfig", "settings"]
