"""
Markdown 渲染器:把 ReviewReport 转成毕设 deliverable 用的 .md 报告。

报告分 4 段:
  1. 报告头(时间、metrics 概览)
  2. 严重级别分布表(by_severity / by_category / by_source)
  3. 按类别分组的 finding 列表
  4. 总结(summary 段,V1 静态为空,V2 LLM 才有)

零依赖(不引入 jinja2,直接用 str.format 拼,够用就行)。
"""

from typing import List

from ..schemas import Finding, ReviewReport


class MarkdownRenderer:
    """ReviewReport → Markdown 字符串。"""

    def render(self, report: ReviewReport) -> str:
        """主入口:返回完整 Markdown 文本。"""
        sections = [
            self._render_header(report),
            self._render_metrics(report),
            self._render_findings_grouped(report.findings),
            self._render_summary(report.summary),
        ]
        return "\n\n".join(s for s in sections if s)

    def render_to_file(self, report: ReviewReport, path: str = "docs/review_report.md") -> None:
        """便捷方法:渲染并写入文件(UTF-8 编码)。默认保存到 docs/review_report.md。"""
        md = self.render(report)
        with open(path, "w", encoding="utf-8") as f:
            f.write(md)
        print(f"✅ 报告已保存到: {path}")

    # ------------------------------------------------------------
    # 分段渲染
    # ------------------------------------------------------------
    @staticmethod
    def _render_header(report: ReviewReport) -> str:
        req = report.request
        sev = report.metrics.get("by_severity", {})
        return (
            f"# 代码审查报告\n\n"
            f"- **审查时间**:{report.timestamp or '未知'}\n"
            f"- **审查模式**:`{req.mode}`\n"
            f"- **文件**:`{req.source if req.mode == 'file' else '<inline>'}`\n"
            f"- **发现总数**:**{report.metrics.get('total', 0)}** 条 "
            f"(error: {sev.get('error', 0)} | "
            f"warning: {sev.get('warning', 0)} | "
            f"info: {sev.get('info', 0)})"
        )

    @staticmethod
    def _render_metrics(report: ReviewReport) -> str:
        m = report.metrics
        by_sev = m.get("by_severity", {})
        by_cat = m.get("by_category", {})
        by_src = m.get("by_source", {})

        def _format_dict(d: dict) -> str:
            if not d:
                return "（无）"
            return "<br>".join(f"`{k}`: {v}" for k, v in sorted(d.items(), key=lambda x: -x[1]))

        return (
            f"## 📊 审查概览\n\n"
            f"| 维度 | 分布 |\n"
            f"|---|---|\n"
            f"| **按严重级别** | {_format_dict(by_sev)} |\n"
            f"| **按问题类别** | {_format_dict(by_cat)} |\n"
            f"| **按工具来源** | {_format_dict(by_src)} |"
        )

    @staticmethod
    def _render_findings_grouped(findings: List[Finding]) -> str:
        if not findings:
            return "## ✅ 审查结果\n\n未发现任何问题,代码质量良好。"

        # 按 category 分组
        groups: dict = {}
        for f in findings:
            groups.setdefault(f.category, []).append(f)

        lines = ["## 📋 问题详情"]
        category_titles = {
            "style": "🎨 风格问题",
            "bug": "🐛 Bug 模式",
            "security": "🛡️ 安全问题",
            "complexity": "📊 复杂度/结构",
            "performance": "⚡ 性能问题",
            "doc": "📝 文档缺失",
        }

        for cat, items in sorted(groups.items()):
            title = category_titles.get(cat, f"其他 ({cat})")
            lines.append(f"\n### {title} ({len(items)} 条)\n")
            lines.append("| 严重 | 行号 | 规则 | 描述 | 建议 |")
            lines.append("|---|---|---|---|---|")
            for f in items:
                col_info = f":{f.column}" if f.column else ""
                sev_emoji = {"error": "🔴", "warning": "🟡", "info": "🔵"}.get(f.severity, "")
                msg_escaped = f.message.replace(chr(10), " ").replace("|", "\\|")
                sug_escaped = (f.suggestion or "—").replace(chr(10), " ").replace("|", "\\|")
                lines.append(
                    f"| {sev_emoji} {f.severity} | "
                    f"{f.line}{col_info} | "
                    f"`{f.rule_id}` | "
                    f"{msg_escaped} | "
                    f"{sug_escaped} |"
                )

        return "\n".join(lines)

    @staticmethod
    def _render_summary(summary: str) -> str:
        if not summary:
            return ""
        return f"## 💡 总结\n\n{summary}"


# ============================================================
# 学习用:直接 python markdown_renderer.py 体验
# ============================================================
if __name__ == "__main__":
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).parent.parent.parent))

    from code_review_agent.schemas import ReviewRequest
    from code_review_agent.orchestrator import ReviewOrchestrator
    from code_review_agent.rendering.markdown_renderer import MarkdownRenderer

    sample = '''
import os
def add_item(item, items=[]):
    items.append(item)
    return items

def get_user(uid):
    sql = "SELECT * FROM users WHERE id=" + str(uid)
    return db.query(sql)
'''
    req = ReviewRequest(mode="snippet", source=sample)
    report = ReviewOrchestrator().review(req)
    renderer = MarkdownRenderer()
    print(renderer.render(report))         # 终端输出
    renderer.render_to_file(report)         # 存到 docs/review_report.md
