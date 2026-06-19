"""
渲染层:把 ReviewReport 变成各种格式的输出(Markdown / JSON)。
"""
from .markdown_renderer import MarkdownRenderer
from .json_renderer import JsonRenderer

__all__ = ["MarkdownRenderer", "JsonRenderer"]
