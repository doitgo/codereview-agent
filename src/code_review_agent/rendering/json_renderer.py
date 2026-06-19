"""
JSON 渲染器:把 ReviewReport 序列化成标准 JSON(供 CI 消费)。
"""

import json

from ..schemas import ReviewReport


class JsonRenderer:
    """ReviewReport → JSON 字符串(UTF-8,带缩进)。"""

    def render(self, report: ReviewReport) -> str:
        return report.model_dump_json(indent=2, ensure_ascii=False)

    def render_to_file(self, report: ReviewReport, path: str) -> None:
        with open(path, "w", encoding="utf-8") as f:
            f.write(self.render(report))
