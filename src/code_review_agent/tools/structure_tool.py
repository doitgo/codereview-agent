"""
StructureTool —— 第一个审查工具。

职责:用 Python 标准库 ast 分析代码结构,产出"结构层"的 Finding 和度量数据。

设计要点:
  · 不依赖任何第三方库 (零依赖)
  · 演示"AST 遍历 → 翻译成 Finding"的范式
  · 之后的 BugPatternTool / DocstringTool / DuplicateTool 都会沿用这一思路
"""

import ast
from typing import List

from ..schemas import Finding
from .base import BaseReviewTool


class StructureTool(BaseReviewTool):
    """统计函数/类数量,并对"过长/过深"等结构问题产出 finding。"""

    category = "complexity"  # 本工具产出的 finding 都属于复杂度/结构类

    # 阈值,后续可改成从 config 读取
    MAX_FUNCTIONS = 20
    MAX_FUNCTION_LENGTH = 50  # 单函数最多 50 行
    MAX_NESTING_DEPTH = 4     # 最大嵌套深度

    def __init__(self):
        super().__init__(
            name="structure_analysis",
            description="分析 Python 代码的结构:函数数、类数、单函数长度、嵌套深度",
        )

    # ------------------------------------------------------------
    # 核心:把 AST 节点翻译成 Finding
    # ------------------------------------------------------------
    def _analyze(self, code: str, file: str) -> List[Finding]:
        findings: List[Finding] = []

        # ① 语法层:解析失败直接返回一条 error
        try:
            tree = ast.parse(code)
        except SyntaxError as e:
            findings.append(Finding(
                rule_id="ST000",
                category="bug",
                severity="error",
                file=file,
                line=e.lineno or 1,
                column=e.offset or 0,
                message=f"语法错误: {e.msg}",
                source=self.name,
            ))
            return findings

        # ② 收集函数和类
        functions = [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)]
        classes = [n for n in ast.walk(tree) if isinstance(n, ast.ClassDef)]

        # ③ 模块函数过多 → 一条 finding
        if len(functions) > self.MAX_FUNCTIONS:
            findings.append(Finding(
                rule_id="ST001",
                category="complexity",
                severity="warning",
                file=file,
                line=1,
                message=f"模块函数过多 ({len(functions)} 个 > {self.MAX_FUNCTIONS}),建议拆分",
                suggestion="考虑按职责拆成多个模块",
                source=self.name,
            ))
        if len(classes) > self.MAX_FUNCTIONS:
            findings.append(Finding(
                rule_id="ST001",
                category="complexity",
                severity="warning",
                file=file,
                line=1,
                message=f"模块类过多 ({len(classes)} 个 > {self.MAX_FUNCTIONS}),建议拆分",
                suggestion="考虑按职责拆成多个模块",
                source=self.name,
            ))
        # ④ 单函数过长 → 每个超长函数一条 finding
        for fn in functions:
            length = self._node_length(fn)
            if length > self.MAX_FUNCTION_LENGTH:
                findings.append(Finding(
                    rule_id="ST002",
                    category="complexity",
                    severity="warning",
                    file=file,
                    line=fn.lineno,
                    end_line=fn.end_lineno,
                    message=f"函数 `{fn.name}` 过长 ({length} 行 > {self.MAX_FUNCTION_LENGTH})",
                    suggestion="拆分成更小的函数",
                    source=self.name,
                ))

        # ⑤ 嵌套过深 → 每个超深函数一条 finding
        for fn in functions:
            depth = self._max_nesting_depth(fn)
            if depth > self.MAX_NESTING_DEPTH:
                findings.append(Finding(
                    rule_id="ST003",
                    category="complexity",
                    severity="warning",
                    file=file,
                    line=fn.lineno,
                    message=f"函数 `{fn.name}` 嵌套过深 ({depth} 层 > {self.MAX_NESTING_DEPTH})",
                    suggestion="早返回、抽取子函数、用守卫语句减少嵌套",
                    source=self.name,
                ))

        return findings

    # ------------------------------------------------------------
    # 辅助方法
    # ------------------------------------------------------------
    @staticmethod
    def _node_length(node: ast.AST) -> int:
        """节点行数 = end_lineno - lineno + 1。"""
        start = getattr(node, "lineno", 0)
        end = getattr(node, "end_lineno", start)
        return max(0, end - start + 1)

    @classmethod
    def _max_nesting_depth(cls, node: ast.AST, current: int = 0) -> int:
        """递归求 if/for/while/try/with 的最大嵌套深度。"""
        nesting_nodes = (ast.If, ast.For, ast.While, ast.Try, ast.With,
                         ast.AsyncFor, ast.AsyncWith)
        depth = current
        for child in ast.iter_child_nodes(node):
            child_depth = current + 1 if isinstance(child, nesting_nodes) else current
            depth = max(depth, cls._max_nesting_depth(child, child_depth))
        return depth


# ============================================================
# 学习用:直接 python structure_tool.py 体验
# ============================================================
if __name__ == "__main__":
    sample = '''
def deeply_nested(x):
    if x > 0:
        for i in range(x):
            if i % 2 == 0:
                while i < 10:
                    if i == 5:
                        return i
    return 0

def too_long():
''' + "    pass\n" * 60  # 故意制造超长函数

    tool = StructureTool()
    result = tool.run({"code": sample, "file": "demo.py"})
    print(result)
