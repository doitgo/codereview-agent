"""
本模块定义 CodeReviewAgent 全项目共用的数据契约 (data contract)。

所有 Tool、Orchestrator、Renderer、Agent 之间传递的数据必须使用本模块定义的类型。
本模块不依赖任何业务模块,可被任意模块安全导入。

设计原则:
1. 只放"数据形状",不放"业务逻辑"。
2. 用 pydantic v2 做运行时校验,LLM 返回的脏数据进来即报错。
3. 字段是"所有审查工具的最大公约数",不为某一个工具特化。
"""

from typing import List, Literal, Optional, Dict, Any
from pydantic import BaseModel, Field


# ============================================================
# A. 类型别名 (Literal):给字段限定取值范围
# ============================================================
# 用 Literal 而不是 Enum,理由:
#   - 无需 import,语义直观
#   - pydantic 自动校验,传错值直接抛 ValidationError
#   - LLM 输出的 JSON 字符串可以直接被接住

Severity = Literal["info", "warning", "error"]
"""严重级别。info=提示, warning=警告, error=必须修复。"""

Category = Literal["style", "bug", "security", "performance", "complexity", "doc"]
"""问题类别。决定 Finding 在报告里分到哪一节。"""

ReviewMode = Literal["file", "snippet", "diff", "project"]
"""审查输入模式。V1 仅实现 file 和 snippet,diff/project 留待 V2。"""


# ============================================================
# B. 核心数据模型:Finding (全项目"通用货币")
# ============================================================

class Finding(BaseModel):
    """
    一条审查结论 —— 整个项目的核心数据单元。

    无论来自 ruff、bandit、radon、自研 AST 规则,还是 LLM,
    一切审查产出都必须包装成 Finding,下游模块才认。
    """

    # --- 必填字段 (所有来源都必须给出) ---

    rule_id: str = Field(
        ...,
        description="规则唯一标识。约定:ruff 用 E501, bandit 用 B608, 自研用 BP001 等。",
        examples=["BP001", "E501", "B608"],
    )

    category: Category = Field(
        ...,
        description="问题类别,决定报告分节。",
    )

    severity: Severity = Field(
        ...,
        description="严重级别,决定排序和过滤。",
    )

    file: str = Field(
        ...,
        description="出问题的文件路径。snippet 模式下可填 '<inline>'。",
    )

    line: int = Field(
        ...,
        ge=1,  # ge = greater or equal,行号必须 ≥ 1
        description="起始行号 (1-based)。",
    )

    message: str = Field(
        ...,
        min_length=1,
        description="人类可读的问题描述。",
    )

    source: str = Field(
        ...,
        description="该 Finding 来自哪个工具,便于调试与去重。",
        examples=["ruff", "bandit", "radon", "bug_pattern", "llm"],
    )

    # --- 可选字段 (部分工具才有) ---

    column: Optional[int] = Field(
        default=None,
        ge=0,
        description="列号 (0-based)。radon 等函数级工具没有此信息。",
    )

    end_line: Optional[int] = Field(
        default=None,
        description="结束行号 (仅多行问题如重复代码需要)。",
    )

    suggestion: str = Field(
        default="",
        description="改进建议。可空。",
    )

    code_snippet: str = Field(
        default="",
        description="命中行附近代码片段,3~5 行,用于报告渲染。",
    )


# ============================================================
# C. 入参 / 出参封装
# ============================================================

class ReviewRequest(BaseModel):
    """一次审查请求 —— 用户/CLI 给 Orchestrator 的入参。"""

    mode: ReviewMode = Field(
        ...,
        description="输入模式。file=路径, snippet=字符串, diff=patch, project=目录。",
    )

    source: str = Field(
        ...,
        description="按 mode 解读:file→路径, snippet→源码字符串, diff→patch 内容。",
    )

    language: Literal["python"] = Field(
        default="python",
        description="语言。V1 仅支持 python,字段保留供 V2 扩展。",
    )

    rules: Optional[List[str]] = Field(
        default=None,  # 注意:不能写 default=[],会踩可变默认参数坑
        description="启用的规则 ID 白名单。None=全部启用。",
    )

    severity_threshold: Severity = Field(
        default="info",
        description="最低显示严重级别。低于此级别的 finding 会被过滤。",
    )

    include_llm_review: bool = Field(
        default=True,
        description="是否调用 LLM 做语义补充审查。False=纯静态审查 (省 token, 跑测试用)。",
    )


class ReviewReport(BaseModel):
    """一份完整审查报告 —— Orchestrator 给用户的最终产物。"""

    request: ReviewRequest = Field(
        ...,
        description="原始请求,便于回溯本次审查的输入。",
    )

    findings: List[Finding] = Field(
        default_factory=list,
        description="本次审查的全部 finding (已去重、已按严重级别排序)。",
    )

    metrics: Dict[str, Any] = Field(
        default_factory=dict,
        description="结构化度量值,如 {'函数数': 5, '平均圈复杂度': 4.2}。",
    )

    summary: str = Field(
        default="",
        description="LLM 生成的总体性自然语言总结。可空。",
    )

    timestamp: str = Field(
        ...,
        description="审查发起时间 (ISO 8601 字符串)。"
                    "由调用方注入,本模型不自动生成,这样测试可复现。",
        examples=["2026-06-11T14:30:00"],
    )


# ============================================================
# D. LLM 专用模型:接住 LLM 输出再转成正经 Finding
# ============================================================
# LLM 的 JSON 输出经常缺字段、字段名不准,直接套 Finding 会大量 ValidationError。
# 用宽松的"草稿"模型先接住,Agent 内部再补全字段、转成正经 Finding。

class LLMFindingDraft(BaseModel):
    """LLM 吐出的 finding 草稿。字段比 Finding 宽松,允许缺失。"""

    category: Category
    severity: Severity
    line: int = Field(..., ge=1)
    message: str

    # 下面这些 LLM 经常给不出,容忍缺失
    rule_id: Optional[str] = None
    column: Optional[int] = None
    suggestion: str = ""


class LLMReviewResponse(BaseModel):
    """LLM 一次审查回话的整体响应。"""

    drafts: List[LLMFindingDraft] = Field(
        default_factory=list,
        description="LLM 识别出的 finding 草稿列表。",
    )

    summary: str = Field(
        default="",
        description="LLM 对全文的总结性评价。",
    )


# ============================================================
# E. 学习用:Demo & 自检
# ============================================================
# 直接 `python schemas.py` 运行,会跑下面这些示例。
# 真实使用时不会执行,只是给你看"这些类怎么用"。

if __name__ == "__main__":
    # 示例 1: 构造一个 Finding
    f = Finding(
        rule_id="BP001",
        category="bug",
        severity="error",
        file="sample.py",
        line=12,
        column=8,
        message="函数使用了可变默认参数 list,可能导致状态泄漏",
        suggestion="将默认值改为 None,在函数体内初始化",
        source="bug_pattern",
        code_snippet="def add_item(item, items=[]):  # ← 这里",
    )
    print("Finding 序列化:")
    print(f.model_dump_json(indent=2))
    print()

    # 示例 2: 故意传非法 severity,看 pydantic 报错
    try:
        Finding(
            rule_id="X",
            category="bug",
            severity="critical",  # ← 非法值,不在 Severity 范围内
            file="x.py",
            line=1,
            message="x",
            source="x",
        )
    except Exception as e:
        print("✅ 校验生效,非法 severity 被拦截:")
        print(type(e).__name__, str(e)[:120], "...")
    print()

    # 示例 3: 构造一份完整 Report
    report = ReviewReport(
        request=ReviewRequest(mode="snippet", source="print('hi')"),
        findings=[f],
        metrics={"函数数": 1, "代码行数": 1},
        summary="代码简短,但存在可变默认参数问题。",
        timestamp="2026-06-11T14:30:00",
    )
    print("Report 字段:", list(report.model_dump().keys()))
