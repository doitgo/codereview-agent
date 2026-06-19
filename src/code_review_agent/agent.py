"""
agent.py —— LLM 语义审查层 (V2 升级路径)。

V1 (orchestrator) 已经能跑通"4 工具 + 静态审查 + ReviewReport",
本模块在 V1 之上接入 LLM,做两件 V1 做不到的事:
  1. 补 V1 工具**没覆盖**的语义问题(命名是否合理、逻辑是否清晰、是否有 docstring)
  2. 给出一段**自然语言总结**(给人类快速理解全貌)

【关键设计:分工】
  Orchestrator: 负责"确定性扫描"(规则匹配,零幻觉)
  Agent:        负责"语义补充"(LLM 推理,可能幻觉,但能抓软问题)

LLM 只看 Orchestrator 给的基线 + 源码,不会重复跑 ruff/bandit,
也不会在已知 finding 上瞎编,有效抑制幻觉。
"""

import json
import re
from typing import List, Tuple

from hello_agents import HelloAgentsLLM, ReActAgent
from hello_agents.tools import ToolRegistry

from .schemas import Finding, LLMReviewResponse
from .tools import (
    BugPatternTool,
    StructureTool,
    StyleTool,
    SecurityTool,
)


# ============================================================
# System Prompt:决定 LLM 行为的关键
# ============================================================
SYSTEM_PROMPT = """你是一位经验丰富的 Python 代码审查专家,与 4 个工具协作完成审查:

  1. structure_analysis - 代码结构(函数长度、嵌套深度)
  2. style_check       - PEP 8 风格(行宽、缩进、命名)
  3. bug_pattern       - AST bug 模式(可变默认参数、裸 except、== None)
  4. security_scan     - 安全漏洞(SQL 注入、硬编码密码、eval、pickle)

【你的任务】
  Orchestrator 已经用这 4 个工具产出了一份"基线 finding 列表"。
  你的工作是**补全 V1 工具没覆盖的语义问题**:

  ✓ 命名是否清晰(变量/函数名是否表意)
  ✓ 业务逻辑是否合理(参数顺序、条件分支是否合理)
  ✓ docstring / 注释是否充分
  ✓ 代码风格是否符合"读起来顺畅"
  ✓ 异常处理是否充分(可能漏 catch 的场景)

【硬性约束】
  - 不要重复报告基线 finding 里已经有的问题
  - 只输出**新增的** finding
  - 每条 finding 给出:category (style/bug/security/performance/complexity/doc)、
    severity (info/warning/error)、line、message、suggestion(可空)

【输出格式】
  严格按以下 JSON 格式输出,不要包含其他内容(不要 markdown 代码块标记):

  {
    "drafts": [
      {
        "category": "doc",
        "severity": "info",
        "line": 5,
        "message": "函数 get_user 缺少 docstring",
        "suggestion": "添加 docstring 说明参数和返回值"
      }
    ],
    "summary": "代码整体结构清晰,但缺少文档和部分错误处理,建议补充。"
  }

  如果没有发现新增问题,返回:
  {"drafts": [], "summary": "已覆盖,未发现新问题。"}
"""


# ============================================================
# 工厂:构建带 4 个工具的 ReActAgent
# ============================================================
def build_review_agent(llm: HelloAgentsLLM = None) -> ReActAgent:
    """
    构建一个 ReActAgent,注册全部 4 个审查工具。

    参数:
      llm: 可选。None 时用默认 HelloAgentsLLM(读 .env 里的 LLM_API_KEY 等)
    """
    if llm is None:
        llm = HelloAgentsLLM()

    # 注册 4 个工具
    registry = ToolRegistry()
    registry.register_tool(StructureTool())
    registry.register_tool(StyleTool())
    registry.register_tool(BugPatternTool())
    registry.register_tool(SecurityTool())

    agent = ReActAgent(
        name="CodeReviewAgent",
        llm=llm,
        tool_registry=registry,
        system_prompt=SYSTEM_PROMPT,
        max_steps=6,
    )
    return agent


# ============================================================
# 主流程:调用 Agent 做语义补充审查
# ============================================================
def llm_semantic_review(
    code: str,
    static_findings: List[Finding],
    file: str = "<inline>",
) -> Tuple[List[Finding], str]:
    """
    让 LLM 审阅代码 + 基线 finding,返回 (新 finding 列表, 自然语言总结)。

    关键流程:
      1. 把基线 finding 转成精简文字喂给 LLM(避免重复)
      2. 调 ReActAgent
      3. 解析 LLM 输出的 JSON(兜底:正则抽取 + 异常转 finding)
      4. 把 LLM 的 drafts 转成正经 Finding(补齐 file/source/rule_id)
    """
    agent = build_review_agent()

    # 1. 构造 prompt:基线 finding + 源码
    baseline_text = _format_baseline(static_findings)
    user_prompt = f"""以下是已经通过 4 个静态工具发现的基线问题(请勿重复报告):

{baseline_text}

========================================
待审查的代码 ({file}):
========================================
```python
{code}
```

请基于以上基线和代码,补全 V1 工具未覆盖的语义问题,并给出 JSON 格式的输出。"""

    # 2. 调 Agent
    raw_response = agent.run(user_prompt)

    # 3. 解析 LLM 输出
    llm_output = _parse_llm_output(raw_response)

    # 4. drafts → Finding(补齐默认字段)
    new_findings = [
        Finding(
            rule_id=f"LLM_{d.category.upper()}_{i+1:03d}",
            category=d.category,
            severity=d.severity,
            file=file,
            line=d.line,
            message=d.message,
            suggestion=d.suggestion or "",
            source="llm",
        )
        for i, d in enumerate(llm_output.drafts)
    ]

    return new_findings, llm_output.summary


# ============================================================
# 辅助
# ============================================================
def _format_baseline(findings: List[Finding]) -> str:
    """把 List[Finding] 压成短文本喂给 LLM。"""
    if not findings:
        return "（基线扫描无问题）"
    lines = []
    for f in findings:
        lines.append(f"  - [{f.severity}] {f.file}:{f.line} {f.rule_id}: {f.message}")
    return "\n".join(lines)


def _parse_llm_output(raw: str) -> LLMReviewResponse:
    """
    从 LLM 原始输出中抽 JSON,三道兜底:
      1. 直接 json.loads
      2. 正则抽 {...} 块
      3. 都失败 → 返回空 response + 错误总结
    """
    raw = raw.strip()

    # 1. 直接试
    try:
        data = json.loads(raw)
        return LLMReviewResponse(**data)
    except Exception:
        pass

    # 2. 正则抽第一个 {...} 块
    match = re.search(r"\{.*\}", raw, re.DOTALL)
    if match:
        try:
            data = json.loads(match.group())
            return LLMReviewResponse(**data)
        except Exception:
            pass

    # 3. 全失败
    return LLMReviewResponse(
        drafts=[],
        summary=f"[LLM 输出解析失败] 原始响应: {raw[:200]}...",
    )


# ============================================================
# 学习用:直接 python -m src.code_review_agent.agent 体验
# ============================================================
if __name__ == "__main__":
    from dotenv import load_dotenv
    from .orchestrator import ReviewOrchestrator
    from .schemas import ReviewRequest

    load_dotenv()

    SAMPLE = '''
import os

def add_item(item, items=[]):
    items.append(item)
    return items

def get_user(uid):
    sql = "SELECT * FROM users WHERE id=" + str(uid)
    return db.query(sql)
'''

    req = ReviewRequest(mode="snippet", source=SAMPLE)
    report = ReviewOrchestrator().review(req)

    print(f"=== V1 静态扫描: {len(report.findings)} 条 finding ===")
    for f in report.findings:
        print(f"  [{f.severity:7}] {f.file}:{f.line:3}  {f.rule_id:8} {f.message[:60]}")

    print(f"\n=== 调用 LLM 做语义补充 ===")
    new_findings, summary = llm_semantic_review(SAMPLE, report.findings, "<inline>")

    print(f"LLM 补充: {len(new_findings)} 条 finding")
    for f in new_findings:
        print(f"  [{f.severity:7}] {f.file}:{f.line:3}  {f.rule_id:14} {f.message[:60]}")

    print(f"\n=== 总结 ===")
    print(summary)
