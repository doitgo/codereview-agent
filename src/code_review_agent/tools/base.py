"""
BaseReviewTool —— 所有审查工具的基类。

继承自 HelloAgents 的 Tool,让 Agent 能识别和调用;
同时用 abstractmethod 强制每个子类实现自己的 _analyze 逻辑。

【公共职责】(基类做)
  · 解析 Agent 传来的 parameters,拿到 code 和 file
  · 调子类的 _analyze 得到 List[Finding]
  · 把 Finding 列表序列化成 JSON 字符串(LLM 能看懂、编排器能反序列化)
  · 异常兜底,避免一个工具崩了拖累整条审查链

【特异职责】(子类做)
  · 在 _analyze 里调用各自的引擎(ast / ruff / bandit / radon...)
  · 把原生输出"翻译"成统一的 Finding 列表
"""

import json
from abc import abstractmethod
from typing import Any, Dict, List

from hello_agents.tools import Tool, ToolParameter

from ..schemas import Category, Finding


class BaseReviewTool(Tool):
    """所有代码审查工具的基类。"""

    # 子类必须覆盖:本工具产出 Finding 的类别 (style/bug/security/...)
    category: Category = "bug"  # 占位默认值,子类应重写

    def __init__(self, name: str, description: str):
        super().__init__(name=name, description=description)

    # ------------------------------------------------------------
    # 公共入口:由 Agent 通过 ToolRegistry 调用
    # ------------------------------------------------------------
    def run(self, parameters: Dict[str, Any]) -> str:
        """
        统一入口。返回 JSON 字符串(LLM 可读,Orchestrator 可反序列化)。

        约定参数:
            code (str, 必填): 要分析的源码
            file (str, 可选): 文件名,缺省为 "<inline>"
        """
        code = parameters.get("code", "")
        file = parameters.get("file", "<inline>")

        if not code:
            return json.dumps({"error": "code 参数不能为空", "findings": []},
                              ensure_ascii=False)

        try:
            findings = self._analyze(code, file)
        except Exception as e:
            # 单个工具崩溃不能拖累全局,转成一条 error finding 返回
            findings = [Finding(
                rule_id="TOOL_CRASH",
                category=self.category,
                severity="error",
                file=file,
                line=1,
                message=f"工具 {self.name} 执行异常: {type(e).__name__}: {e}",
                source=self.name,
            )]

        return json.dumps(
            [f.model_dump() for f in findings],
            ensure_ascii=False,
            indent=2,
        )

    # ------------------------------------------------------------
    # 子类必须实现的钩子
    # ------------------------------------------------------------
    @abstractmethod
    def _analyze(self, code: str, file: str) -> List[Finding]:
        """真正的分析逻辑,子类实现。必须返回 Finding 列表。"""
        raise NotImplementedError

    # ------------------------------------------------------------
    # 公共参数声明(HelloAgents 用它告诉 LLM 如何调用本工具)
    # ------------------------------------------------------------
    def get_parameters(self) -> List[ToolParameter]:
        return [
            ToolParameter(
                name="code", type="string",
                description="要分析的 Python 源码字符串", required=True,
            ),
            ToolParameter(
                name="file", type="string",
                description="源码所属文件名(可选,缺省 <inline>)", required=False,
            ),
        ]
