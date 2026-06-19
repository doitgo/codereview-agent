"""
StyleTool —— 风格检查工具 (集成 ruff)。

ruff 是一个 Rust 写的极快 linter,这里我们用 Python 的 subprocess 调用它,
把 ruff 的 JSON 输出翻译成我们统一的 Finding 列表。

【ruff 原生 JSON 字段对照】
  - code        → 我们的 rule_id   (例 "E501")
  - location    → 我们的 line/column
  - filename    → 我们的 file
  - message     → 我们的 message
  - fix         → 暂忽略(我们只读不改)
"""

import json
import subprocess
from typing import List

from ..schemas import Finding
from .base import BaseReviewTool


class StyleTool(BaseReviewTool):
    """包装 ruff 做 PEP 8 风格检查。"""

    category = "style"

    def __init__(self):
        super().__init__(
            name="style_check",
            description="用 ruff 检查 Python 代码的 PEP 8 风格问题(行长、缩进、命名、导入顺序等)",
        )

    def _analyze(self, code: str, file: str) -> List[Finding]:
        ruff_output_json = self._run_ruff(code, file)
        return self._parse_ruff_output(ruff_output_json, file)

    # ------------------------------------------------------------
    # 辅助方法
    # ------------------------------------------------------------
    def _run_ruff(self, code: str, file: str) -> str:
        """
        调用 ruff 子进程,返回 stdout(JSON 字符串)。

        命令: ruff check --format=json --stdin-filename=<file> -
          - --format=json: 机器可读的 JSON 输出
          - --stdin-filename: 让 ruff 以为代码来自某个文件(影响某些规则)
          - 末尾的 "-" 表示从 stdin 读
        """
        # Windows 中文环境下系统默认编码通常是 GBK(cp936),而 ruff 输出 UTF-8,
        # text=True 不指定 encoding 会用系统默认编码去解 stdout,
        # 一旦 ruff 输出含非 GBK 字符(中文 docstring / emoji / 中文注释)
        # 就会抛 "stream did not contain valid UTF-8" 类的解码异常。
        # 显式指定 encoding='utf-8' + errors='replace' 兜底,跨平台一致。
        result = subprocess.run(
            ["ruff", "check", "--output-format=json", "--stdin-filename", file, "-"],
            input=code,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        # ruff 退出码 0 = 无问题,1 = 有问题但跑完了,其他 = 真错误
        # 有问题时 stdout 仍然有 JSON,我们用或关系判断
        if result.returncode > 1:
            # 真错误(没装等),把 stderr 当错误信息返回 → 让基类记录成 crash
            raise RuntimeError(f"ruff 异常退出: {result.stderr.strip()}")
        return result.stdout

    @staticmethod
    def _parse_ruff_output(ruff_json: str, file: str) -> List[Finding]:
        """
        把 ruff 的 JSON 数组转成 List[Finding]。

        ruff 单条结构:
          {"code": "E501", "message": "...", "location": {"row": 12, "column": 80}}
        """
        if not ruff_json.strip():
            return []  # ruff 没输出说明代码很干净

        ruff_findings = json.loads(ruff_json)
        findings: List[Finding] = []

        for r in ruff_findings:
            loc = r.get("location", {})
            findings.append(Finding(
                rule_id=r.get("code", "RUFF_UNKNOWN"),
                category="style",
                severity="warning",  # ruff 大部分都是 warning,这里统一
                file=file,
                line=loc.get("row", 1),
                column=loc.get("column", 0),
                message=r.get("message", ""),
                source="ruff",
            ))

        return findings


# ============================================================
# 学习用:直接 python style_tool.py 体验
# ============================================================
if __name__ == "__main__":
    sample = '''
import os, sys, json
def foo(x,y):
    pass
'''

    tool = StyleTool()
    try:
        result = tool.run({"code": sample, "file": "demo.py"})
        print(result)
    except Exception as e:
        print(f"❌ 运行失败: {type(e).__name__}: {e}")
        print("提示:先 pip install ruff")
