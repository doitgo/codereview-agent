"""
ReviewOrchestrator —— 审查任务调度器。

职责(V1 纯静态版,不含 LLM):
  1. 接 ReviewRequest
  2. 按顺序调所有工具
  3. 合并 finding 列表
  4. 去重(同一 file + line + rule_id 只保留一条)
  5. 按严重级别降序排序
  6. 计算 metrics(总 finding 数、各类计数)
  7. 包装成 ReviewReport 返回

设计要点:
  · 纯 Python,不依赖 LLM,跑测试时不用配 API key
  · 单一入口 review() → ReviewReport,后面 Agent/LLM 也是调它
  · 异常隔离:单个工具崩了不阻碍其他工具
"""

import json
from datetime import datetime
from typing import Dict, List

from .schemas import Finding, ReviewReport, ReviewRequest
from .tools import (
    BugPatternTool,
    StructureTool,
    StyleTool,
    SecurityTool,
)


# 严重级别排序权重:error 最先
_SEVERITY_ORDER: Dict[str, int] = {
    "error": 0,
    "warning": 1,
    "info": 2,
}


class ReviewOrchestrator:
    """代码审查任务调度器(纯静态版本,不调 LLM)。"""

    def __init__(self):
        # V1 默认启用 4 个工具,后续可从 ReviewRequest.rules 动态过滤
        self.tools = [
            StructureTool(),
            StyleTool(),
            BugPatternTool(),
            SecurityTool(),
        ]

    # ------------------------------------------------------------
    # 主入口
    # ------------------------------------------------------------
    def review(self, request: ReviewRequest) -> ReviewReport:
        """
        同步执行一次完整审查,返回 ReviewReport。

        流程:
          1. 解析 source(目前 V1 只支持 snippet/file 两类)
          2. 逐个工具调用
          3. 收集 → 去重 → 排序 → 统计 → 包装
        """
        code = self._resolve_code(request)
        file = request.source if request.mode == "file" else "<inline>"

        # 1. 收集所有工具的 finding
        all_findings: List[Finding] = []
        for tool in self.tools:
            all_findings.extend(self._run_tool_safely(tool, code, file))

        # 2. 去重
        deduped = self._dedupe(all_findings)

        # 3. 按严重级别 → 文件名 → 行号 排序
        sorted_findings = self._sort(deduped)

        # 4. 计算 metrics
        metrics = self._compute_metrics(sorted_findings)

        # 5. 包装返回
        return ReviewReport(
            request=request,
            findings=sorted_findings,
            metrics=metrics,
            summary="",  # V1 没有 LLM,留空
            timestamp=datetime.now().isoformat(),
        )

    # ------------------------------------------------------------
    # 内部辅助
    # ------------------------------------------------------------
    @staticmethod
    def _resolve_code(request: ReviewRequest) -> str:
        """
        根据 mode 拿到源码字符串。
          - snippet: source 直接是代码
          - file:   source 是文件路径,要读出来
        """
        if request.mode == "snippet":
            return request.source
        if request.mode == "file":
            with open(request.source, "r", encoding="utf-8") as f:
                return f.read()
        # V1 不支持 diff / project
        raise NotImplementedError(
            f"mode={request.mode!r} 留待 V2 实现,当前仅支持 snippet/file"
        )

    @staticmethod
    def _run_tool_safely(tool, code: str, file: str) -> List[Finding]:
        """
        安全地运行一个工具,异常被吞掉转成一条 finding。

        基类 BaseReviewTool.run() 已经做了兜底,所以这里只需
        解析它返回的 JSON 字符串即可。万一解析失败,再兜一次。
        """
        try:
            result_json = tool.run({"code": code, "file": file})
            data = json.loads(result_json)
            return [Finding(**item) for item in data]
        except Exception as e:
            return [Finding(
                rule_id="ORCHESTRATOR_CRASH",
                category="bug",
                severity="error",
                file=file,
                line=1,
                message=f"Orchestrator 调用 {tool.name} 失败: {type(e).__name__}: {e}",
                source="orchestrator",
            )]

    @staticmethod
    def _dedupe(findings: List[Finding]) -> List[Finding]:
        """
        去重:同一 (file, line, rule_id) 只保留第一条。
        不同 severity 的同名 finding 通常代表更严重的一次扫描,
        保留第一次看到的(后续可改成保留更严重的)。
        """
        seen = set()
        unique: List[Finding] = []
        for f in findings:
            key = (f.file, f.line, f.rule_id)
            if key in seen:
                continue
            seen.add(key)
            unique.append(f)
        return unique

    @staticmethod
    def _sort(findings: List[Finding]) -> List[Finding]:
        """排序:严重级别(error 最先) → 文件名 → 行号"""
        return sorted(
            findings,
            key=lambda f: (_SEVERITY_ORDER.get(f.severity, 99), f.file, f.line),
        )

    @staticmethod
    def _compute_metrics(findings: List[Finding]) -> dict:
        """统计各类 finding 数量。"""
        metrics = {
            "total": len(findings),
            "by_severity": {"error": 0, "warning": 0, "info": 0},
            "by_category": {},
            "by_source": {},
        }
        for f in findings:
            metrics["by_severity"][f.severity] = metrics["by_severity"].get(f.severity, 0) + 1
            metrics["by_category"][f.category] = metrics["by_category"].get(f.category, 0) + 1
            metrics["by_source"][f.source] = metrics["by_source"].get(f.source, 0) + 1
        return metrics


# ============================================================
# 学习用:直接 python orchestrator.py 体验
# ============================================================
if __name__ == "__main__":
    sample = '''
import os, sys, json

def add_item(item, items=[]):
    items.append(item)
    return items

def deeply_nested(x):
    if x > 0:
        for i in range(x):
            if i % 2 == 0:
                while i < 10:
                    if i == 5:
                        return i
    return 0

def login(user):
    sql = "SELECT * FROM users WHERE name='" + user + "'"
    return query(sql)
'''

    orchestrator = ReviewOrchestrator()
    request = ReviewRequest(mode="snippet", source=sample)
    report = orchestrator.review(request)

    print(f"=== 审查完成:发现 {report.metrics['total']} 条问题 ===\n")
    print(f"按严重级别: {report.metrics['by_severity']}")
    print(f"按类别:     {report.metrics['by_category']}")
    print(f"按来源:     {report.metrics['by_source']}\n")

    for f in report.findings[:15]:
        print(f"[{f.severity:7}] {f.file}:{f.line:3}  {f.rule_id:8} {f.message}")
