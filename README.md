# CodeReviewAgent · 智能代码审查助手

> 基于 **HelloAgents 框架**构建的 Python 代码审查工具:多静态分析器 + LLM 语义补充,产出可读 Markdown 报告。

[![Python 3.11+](https://img.shields.io/badge/python-3.11+-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)

## 📝 项目简介

`CodeReviewAgent` 是一个智能代码审查助手,能够自动分析 Python 代码的质量、发现潜在问题并提供优化建议。
**核心思路**:用 4 个静态分析工具(ruff / 自研 AST 规则 / bandit / AST 结构检查)做"确定性扫描"得到基线 finding,再让 LLM 在基线之上做"语义补充审查",最后渲染成结构化 Markdown 报告。

解决的核心痛点:
- 人工 review 耗时、易遗漏
- 单一 linter 只能查语法/风格,无法理解代码逻辑
- 现有工具输出格式各异,集成成本高

## ✨ 核心功能

- ✅ **代码结构分析**(AST) — 检测函数过长、嵌套过深
- ✅ **PEP 8 风格检查**(ruff) — 几百条风格规则
- ✅ **AST Bug 模式**(自研) — 可变默认参数、裸 except、== None
- ✅ **安全漏洞扫描**(bandit) — SQL 注入、硬编码密码、eval、pickle
- ✅ **LLM 语义补充**(HelloAgents ReActAgent) — 命名、docstring、业务逻辑
- ✅ **结构化报告**(Markdown + JSON) — 报告 + CI 友好

## 🛠️ 技术栈

| 维度 | 选型 |
|---|---|
| Agent 框架 | `hello-agents[all]>=0.2.7` |
| Agent 范式 | `ReActAgent` (Reasoning + Acting) |
| LLM | 任意 OpenAI 兼容 API(默认 ModelScope Qwen) |
| 静态分析 | `ruff`, `bandit`, `ast`(自研) |
| 数据校验 | `pydantic>=2.0` |
| 模板渲染 | 标准库 str.format(零额外依赖) |
| 配置 | `python-dotenv` |
| 演示载体 | `jupyterlab` |

## 🚀 快速开始

### 环境要求

- Python 3.11+ (hello-agents 硬性要求)
- Windows / macOS / Linux

### 安装依赖

```bash
pip install -r requirements.txt
```

### 配置 LLM

```bash
# 复制模板
cp .env.example .env

# 编辑 .env,填入 LLM_MODEL_ID / LLM_API_KEY / LLM_BASE_URL
```

> ⚠️ 跑纯静态审查(V1)不需要 LLM,**这一步可跳过**。只有跑 V2 语义补充才需要 LLM。

### 运行演示

```bash
# 方式 1:Jupyter Notebook(毕设展示推荐)
jupyter lab
# 打开 main.ipynb,逐格执行

# 方式 2:命令行跑 V1 静态审查
python -m src.code_review_agent.orchestrator

# 方式 3:命令行跑 V1 + V2 (需 LLM)
python -m src.code_review_agent.agent

# 方式 4:生成 Markdown 报告
python -m src.code_review_agent.rendering.markdown_renderer
```

## 📖 使用示例

把待审查的代码放到 `data/sample_code.py`,然后跑 `main.ipynb`,报告会自动生成到 `docs/review_report.md`。

报告长这样:

```markdown
# 代码审查报告

- **审查时间**:2026-06-13T15:30:00
- **发现总数**:**12** 条 (error: 3 | warning: 6 | info: 3)

## 📊 审查概览
| 维度 | 分布 |
|---|---|
| **按严重级别** | `warning`: 6<br>`error`: 3<br>`info`: 3 |
| **按问题类别** | `security`: 5<br>`bug`: 2<br>`style`: 3<br>`complexity`: 2 |
| **按工具来源** | `bandit`: 5<br>`ruff`: 3<br>`bug_pattern`: 2<br>`structure_analysis`: 2 |

## 📋 问题详情
### 🐛 Bug 模式 (2 条)
| 严重 | 行号 | 规则 | 描述 | 建议 |
|---|---|---|---|---|
| 🔴 error | 12 | `BP001` | 函数 add_item 使用了可变类型... | 改用 None 作为默认值... |
...
```

## 🎯 项目亮点

1. **多工具统一架构**:`BaseReviewTool` 抽象基类 + `Finding` 统一数据结构,新增审查工具 = 新增一个类,不改主流程
2. **自研 AST 规则**:零依赖的 BugPatternTool(BP001~BP003),用 ast.NodeVisitor 模式匹配,易于扩展
3. **抗幻觉设计**:LLM 只看 V1 基线 + 源码,不重复报告,且输出受 `LLMReviewResponse` schema 强约束
4. **两层异常兜底**:基类 `TOOL_CRASH` + 编排器 `ORCHESTRATOR_CRASH`,单工具故障不影响全局
5. **零外部模板依赖**:Markdown 渲染用 `str.format` 拼,毕设演示 + CI 集成都方便

## 📁 项目结构

```
graduationProject/
├── README.md
├── requirements.txt
├── .env.example
├── .gitignore
├── main.ipynb                # 演示 Notebook
├── data/
│   └── sample_code.py        # 故意写满问题的演示代码
├── docs/
│   ├── ARCHITECTURE.md       # 架构设计文档
│   ├── phase1-summary.md     # 阶段总结
│   ├── phase2-summary.md
│   └── review_report.md      # 生成的报告(默认输出位置)
├── scripts/
│   └── demo_e2e.py           # 端到端演示脚本
├── outputs/                  # 备选报告输出位置(.gitignored)
└── src/
    └── code_review_agent/
        ├── __init__.py
        ├── schemas.py        # 数据契约(Finding 等)
        ├── orchestrator.py   # 多工具调度
        ├── agent.py          # ReActAgent + LLM
        ├── cli.py
        ├── tools/
        │   ├── base.py             # BaseReviewTool
        │   ├── structure_tool.py   # AST 结构
        │   ├── style_tool.py       # ruff
        │   ├── bug_pattern_tool.py # 自研 AST
        │   └── security_tool.py    # bandit
        ├── engines/                 # (V2 扩展预留)
        ├── rendering/
        │   ├── markdown_renderer.py
        │   └── json_renderer.py
        └── config/                  # 规则配置(V2 扩展)
```

## 🔮 未来计划

- [ ] 多语言支持(JS/TS via tree-sitter)
- [ ] Git diff 增量审查(只审变更行)
- [ ] Auto-fix:ruff `--fix` 集成
- [ ] GitHub Action:PR 自动评论
- [ ] 多 Agent 协作(风格/安全/性能 Agent 拆分)

## 🤝 贡献指南

欢迎 Issue 和 PR!
代码规范:遵循 `ruff` 检查(`ruff check .`)。

## 📄 许可证

MIT License

## 👤 作者

- 毕业设计作品
- 框架: [Hello-Agents](https://github.com/datawhalechina/hello-agents)

## 🙏 致谢

感谢 Datawhale 社区和 Hello-Agents 项目!
