"""
CodeReviewAgent 命令行入口 (CLI)。

V1 仅支持静态审查(不调 LLM),提供两种用法:

    # 审查单个文件,报告输出到 docs/review_report.md
    python -m src.code_review_agent.cli review path/to/file.py

    # 直接传一段代码字符串(配合 --snippet),报告打到 stdout
    python -m src.code_review_agent.cli review --snippet "def f(x=[]): ..."

    # 把报告写到指定路径(默认 docs/review_report.md)
    python -m src.code_review_agent.cli review path/to/file.py -o outputs/report.md
"""

import argparse
import sys
from pathlib import Path

from .orchestrator import ReviewOrchestrator
from .schemas import ReviewRequest


def build_parser() -> argparse.ArgumentParser:
    """构造顶层 argparse。"""
    parser = argparse.ArgumentParser(
        prog="code-review-agent",
        description="基于多静态分析器的 Python 代码审查 CLI(V1 不依赖 LLM)",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    # ----- review 子命令 -----
    p_review = sub.add_parser(
        "review",
        help="审查一个文件或一段代码片段",
        description="对单个 Python 文件或一段代码字符串执行 4 工具静态审查",
    )
    p_review.add_argument(
        "source",
        help="待审查的 Python 文件路径,或配合 --snippet 时作为代码字符串",
    )
    p_review.add_argument(
        "--snippet",
        action="store_true",
        help="把 source 当作代码片段而非文件路径",
    )
    p_review.add_argument(
        "-o", "--output",
        default="docs/review_report.md",
        help="Markdown 报告输出路径(默认 docs/review_report.md)",
    )
    p_review.add_argument(
        "--no-output",
        action="store_true",
        help="不写文件,只把摘要打到 stdout",
    )

    return parser


def run_review(args: argparse.Namespace) -> int:
    """执行 review 子命令,返回 process exit code。"""
    mode = "snippet" if args.snippet else "file"
    request = ReviewRequest(mode=mode, source=args.source)

    report = ReviewOrchestrator().review(request)
    metrics = report.metrics
    total = metrics.get("total", 0)

    # ----- stdout 摘要 -----
    print(f"=== 审查完成:发现 {total} 条问题 ===")
    print(f"按严重级别: {metrics.get('by_severity')}")
    print(f"按类别:     {metrics.get('by_category')}")
    print(f"按来源:     {metrics.get('by_source')}\n")
    for f in report.findings[:20]:
        print(f"[{f.severity:7}] {f.file}:{f.line:3}  {f.rule_id:8} {f.message}")

    # ----- 写 Markdown 报告 -----
    if args.no_output:
        return 0

    # 延后 import,避免没装 jinja/pydantic 时 CLI 起不来
    from .rendering.markdown_renderer import MarkdownRenderer
    MarkdownRenderer().render_to_file(report, args.output)
    print(f"\n✅ Markdown 报告已写入: {args.output}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "review":
        try:
            return run_review(args)
        except FileNotFoundError as e:
            print(f"❌ 文件未找到: {e.filename}", file=sys.stderr)
            return 2
        except NotImplementedError as e:
            print(f"❌ 不支持的输入: {e}", file=sys.stderr)
            return 2
    return 0  # argparse 在缺子命令时会自己 exit


if __name__ == "__main__":
    sys.exit(main())