"""
BugPatternTool —— 自研 AST 规则检测常见 Python 反模式。

零依赖,纯 ast.NodeVisitor 实现 V1 阶段 3 条最常见、最易理解的规则:

  BP001 可变默认参数    def f(x=[])        → 状态泄漏隐患
  BP002 裸 except        try:... except:    → 会吞掉 KeyboardInterrupt
  BP003 == None          if x == None:      → 应写成 is None

未来 V2 计划扩展:
  BP004 eval/exec 调用
  BP005 print 在非 __main__ 模块
  BP006 函数参数 > 7 个
  BP007 嵌套层数 > 4
"""

import ast
from typing import List

from ..schemas import Finding
from .base import BaseReviewTool


class BugPatternTool(BaseReviewTool):
    """检测常见 Python Bug 模式(基于 AST 节点匹配)。"""

    category = "bug"

    def __init__(self):
        super().__init__(
            name="bug_pattern",
            description="用 AST 节点匹配检测常见 Python Bug 模式:可变默认参数、裸 except、== None 等",
        )

    # ------------------------------------------------------------
    # 主流程
    # ------------------------------------------------------------
    def _analyze(self, code: str, file: str) -> List[Finding]:
        try:
            tree = ast.parse(code)
        except SyntaxError as e:
            return [Finding(
                rule_id="BP000",
                category="bug",
                severity="error",
                file=file,
                line=e.lineno or 1,
                column=e.offset or 0,
                message=f"语法错误,无法继续分析: {e.msg}",
                source=self.name,
            )]

        visitor = _BugPatternVisitor(file=file, source=self.name)
        visitor.visit(tree)
        return visitor.findings


# ============================================================
# 内部 Visitor:遍历 AST 节点,匹配规则
# ============================================================
# 把"匹配规则"独立成类,而不是 if/else 堆在 _analyze 里,
# 好处:每条规则独立、易扩展(BP004, BP005... 直接加方法即可)

class _BugPatternVisitor(ast.NodeVisitor):
    def __init__(self, file: str, source: str):
        self.file = file
        self.source = source
        self.findings: List[Finding] = []

    # ------------------------------------------------------------
    # BP001 可变默认参数
    # ------------------------------------------------------------
    def visit_FunctionDef(self, node: ast.FunctionDef):
        for default in node.args.defaults + node.args.kw_defaults:
            if default is None:
                continue
            if isinstance(default, (ast.List, ast.Dict, ast.Set)):
                self.findings.append(Finding(
                    rule_id="BP001",
                    category="bug",
                    severity="error",
                    file=self.file,
                    line=node.lineno,
                    message=f"函数 `{node.name}` 使用了可变类型作为默认参数,会在多次调用间共享状态",
                    suggestion="改用 None 作为默认值,在函数体内初始化:`def f(x=None): x = x or []`",
                    source=self.source,
                ))
        # 递归处理嵌套函数/类中的函数
        self.generic_visit(node)

    # ------------------------------------------------------------
    # BP002 裸 except / except Exception 太宽
    # ------------------------------------------------------------
    def visit_ExceptHandler(self, node: ast.ExceptHandler):
        # 裸 except:except: 或 except Exception: 都不应滥用
        if node.type is None:
            rule_id, severity = "BP002", "warning"
            desc = "裸 except 会吞掉 KeyboardInterrupt、SystemExit,通常不是想要的"
        else:
            # 简化:此处只对裸 except 报警,更精细的类型检测留给 BP002+
            rule_id, severity, desc = None, None, None

        if rule_id:
            self.findings.append(Finding(
                rule_id=rule_id,
                category="bug",
                severity=severity,
                file=self.file,
                line=node.lineno,
                message=f"函数 `{ast.unparse(node)}` {desc}" if False else desc,
                suggestion="改用 `except SpecificException as e:` 明确捕获",
                source=self.source,
            ))
        self.generic_visit(node)

    # ------------------------------------------------------------
    # BP003 == None / != None
    # ------------------------------------------------------------
    def visit_Compare(self, node: ast.Compare):
        for op, comparator in zip(node.ops, node.comparators):
            if isinstance(op, (ast.Eq, ast.NotEq)) and isinstance(comparator, ast.Constant) and comparator.value is None:
                self.findings.append(Finding(
                    rule_id="BP003",
                    category="bug",
                    severity="warning",
                    file=self.file,
                    line=node.lineno,
                    message=f"`{ast.unparse(node.left)} {ast.unparse(op)} None` 写法不规范,None 是单例,应用 is/is not",
                    suggestion="改用 `is None` / `is not None`",
                    source=self.source,
                ))
        self.generic_visit(node)


# ============================================================
# 学习用:直接 python bug_pattern_tool.py 体验
# ============================================================
if __name__ == "__main__":
    sample = '''
def add_item(item, items=[]):    # BP001
    items.append(item)
    return items

def fragile():
    try:
        risky()
    except:                        # BP002
        pass

def check(x):
    if x == None:                  # BP003
        return False
    return True
'''
    tool = BugPatternTool()
    result = tool.run({"code": sample, "file": "demo.py"})
    print(result)
