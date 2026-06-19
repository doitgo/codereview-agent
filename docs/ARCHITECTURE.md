# CodeReviewAgent 项目架构设计

> 基于 HelloAgents 框架的智能代码审查助手 —— 完整版架构方案
>
> 适用对象:刚完成 Hello-Agents 教程、准备做毕业设计的开发者
> 设计目标:在教程示例 (`jjyaoao-CodeReviewAgent`) 之上,做到**工程化、可落地、可扩展**

---

## 一、设计目标与边界

### 1.1 必须达成的目标 (MUST)

1. **可靠**:每条结论可追溯到"哪条规则 + 哪个工具 + 哪一行代码"
2. **可控**:静态分析结论确定性 (deterministic),不依赖 LLM 幻觉
3. **可读**:输出对人友好 (Markdown 报告) + 对机器友好 (JSON)
4. **可扩展**:新增一种检查 = 新增一个 Tool,不动主流程
5. **可演示**:Jupyter Notebook 一键跑通,符合毕设提交要求

### 1.2 不在 V1 范围内 (NON-GOAL)

- 多语言全覆盖 (V1 仅 Python,后续扩展 JS/TS)
- IDE 插件 / Web 前端 (放到"未来计划")
- 自动修复 (auto-fix) (V1 仅提建议,不改文件)
- 大模型微调 (用现成 API 即可)

### 1.3 一句话定位

> **"一个由 LLM 驱动的、把多款成熟静态分析器组装成 ReAct Agent 的 Python 代码审查工具,输入是代码或 diff,输出是结构化审查报告。"**

---

## 二、分层架构总览

```
┌─────────────────────────────────────────────────────────────┐
│  ① 接入层 Interface Layer                                    │
│  ┌──────────┐  ┌──────────┐  ┌──────────────┐               │
│  │ CLI 入口 │  │ Notebook │  │ Python API   │   (V1: 三入一) │
│  └────┬─────┘  └────┬─────┘  └──────┬───────┘               │
└───────┼────────────┼────────────────┼───────────────────────┘
        │            │                │
        ▼            ▼                ▼
┌─────────────────────────────────────────────────────────────┐
│  ② 编排层 Orchestration Layer                                │
│  ┌──────────────────────────────────────────────────────┐   │
│  │            ReviewOrchestrator (任务编排器)            │   │
│  │  · 输入路由 (file / diff / project)                  │   │
│  │  · 预处理 (语言识别、片段切分)                        │   │
│  │  · 调用 Agent,聚合结论                                │   │
│  └────────────────────┬─────────────────────────────────┘   │
│                       │                                     │
│  ┌────────────────────▼─────────────────────────────────┐   │
│  │   ReActAgent (HelloAgents) + system_prompt           │   │
│  │   推理范式: ReAct (Thought → Action → Observation)    │   │
│  └────────────────────┬─────────────────────────────────┘   │
└───────────────────────┼─────────────────────────────────────┘
                        │ tool_call
                        ▼
┌─────────────────────────────────────────────────────────────┐
│  ③ 工具层 Tools Layer  (注册到 ToolRegistry)                  │
│  ┌────────────┐ ┌────────────┐ ┌────────────┐ ┌──────────┐  │
│  │ Structure  │ │ Style      │ │ BugPattern │ │ Security │  │
│  │ Tool       │ │ Tool       │ │ Tool       │ │ Tool     │  │
│  └─────┬──────┘ └─────┬──────┘ └─────┬──────┘ └────┬─────┘  │
│  ┌─────▼──────┐ ┌─────▼──────┐ ┌─────▼──────┐ ┌────▼─────┐  │
│  │ Complexity │ │ TypeCheck  │ │ Docstring  │ │ Duplicate│  │
│  │ Tool       │ │ Tool       │ │ Tool       │ │ Tool     │  │
│  └─────┬──────┘ └─────┬──────┘ └─────┬──────┘ └────┬─────┘  │
└────────┼──────────────┼──────────────┼─────────────┼────────┘
         │              │              │             │
         ▼              ▼              ▼             ▼
┌─────────────────────────────────────────────────────────────┐
│  ④ 引擎层 Engine Layer  (确定性分析能力)                       │
│  ┌──────────────┐ ┌──────────────┐ ┌──────────────────┐     │
│  │ AST Engine   │ │ Rule Engine  │ │ External Wrappers│     │
│  │ (ast/cst)    │ │ (yaml 规则库)│ │ ruff/bandit/radon│     │
│  └──────┬───────┘ └──────┬───────┘ └────────┬─────────┘     │
└─────────┼────────────────┼──────────────────┼───────────────┘
          │                │                  │
          ▼                ▼                  ▼
┌─────────────────────────────────────────────────────────────┐
│  ⑤ 数据层 Data Layer                                         │
│  ┌────────────┐ ┌────────────┐ ┌────────────┐ ┌──────────┐  │
│  │ 规则配置   │ │ 报告模板   │ │ Finding    │ │ 历史记录 │  │
│  │ rules.yaml │ │ templates/ │ │ Schema     │ │ (可选)   │  │
│  └────────────┘ └────────────┘ └────────────┘ └──────────┘  │
└─────────────────────────────────────────────────────────────┘
```

### 五层职责一句话

| 层 | 输入 | 输出 | 职责 |
|---|---|---|---|
| ① 接入层 | 命令行参数 / 函数调用 | 标准化的 `ReviewRequest` | 协议适配 |
| ② 编排层 | `ReviewRequest` | `ReviewReport` | 决定"审查策略",驱动 Agent |
| ③ 工具层 | 代码片段 + 参数 | `List[Finding]` | LLM 可调用的能力单元 |
| ④ 引擎层 | 代码片段 | 原始分析结果 | 确定性计算 (不涉及 LLM) |
| ⑤ 数据层 | — | 规则 / 模板 / Schema | 配置与持久化 |

---

## 三、核心数据结构 (贯穿全栈)

### 3.1 输入: `ReviewRequest`

```python
@dataclass
class ReviewRequest:
    mode: Literal["file", "snippet", "diff", "project"]
    language: Literal["python"]            # V1 仅支持 python
    source: str                            # 代码文本 或 文件路径
    rules: Optional[List[str]] = None      # 指定启用的规则集
    severity_threshold: Literal["info", "warning", "error"] = "info"
    include_llm_review: bool = True        # 是否调 LLM 做语义层审查
```

### 3.2 输出: `Finding` (核心审查结论单元)

**所有工具必须返回的统一结构 —— 这是整个项目的"通用货币"**:

```python
@dataclass
class Finding:
    rule_id: str           # 如 "B001", "S101", "C0301"
    category: Literal["style","bug","security","performance","complexity","doc"]
    severity: Literal["info", "warning", "error"]
    file: str
    line: int
    column: int = 0
    end_line: Optional[int] = None
    message: str           # 人类可读的描述
    suggestion: str = ""   # 改进建议
    source: str = ""       # "ruff" / "bandit" / "llm" / "custom"
    code_snippet: str = "" # 命中行附近代码,便于报告渲染
```

> **设计要点**:工具层 → 编排层之间只传 `List[Finding]`,LLM 也被要求把语义分析结论输出成 `Finding` 列表(用 JSON Schema 约束)。这样**结构化报告生成 = 把 Finding 列表渲染成模板**,不需要二次 NLP。

### 3.3 最终报告: `ReviewReport`

```python
@dataclass
class ReviewReport:
    request: ReviewRequest
    findings: List[Finding]
    metrics: Dict[str, Any]   # 函数数、行数、圈复杂度均值等
    summary: str              # LLM 生成的总结性文字
    timestamp: str            # 由外部注入,不在脚本里调 Date.now
```

---

## 四、工具层详细设计

### 4.1 工具清单 (V1 全部 7 个)

| Tool | 引擎 | 输出类别 | 是否依赖外部包 |
|---|---|---|---|
| `StructureTool` | `ast` | metrics + 结构信息 | 无 |
| `StyleTool` | `ruff` 子进程 | `style` | `ruff` |
| `BugPatternTool` | `ast` + 自写规则 | `bug` | 无 |
| `SecurityTool` | `bandit` 子进程 | `security` | `bandit` |
| `ComplexityTool` | `radon` | `complexity` | `radon` |
| `DocstringTool` | `ast` | `doc` | 无 |
| `DuplicateTool` | `tokenize` + hash | `bug` (重复代码) | 无 |

### 4.2 工具基类约定

所有工具继承 HelloAgents 的 `Tool`,并遵守:

```python
class BaseReviewTool(Tool):
    """所有审查工具的基类"""

    category: str = ""   # 子类必须声明

    def run(self, parameters: Dict[str, Any]) -> str:
        code = parameters["code"]
        file = parameters.get("file", "<inline>")
        findings = self._analyze(code, file)
        # 关键:返回 JSON 字符串,LLM 能看懂,编排器也能反序列化
        return json.dumps([asdict(f) for f in findings], ensure_ascii=False)

    def _analyze(self, code: str, file: str) -> List[Finding]:
        raise NotImplementedError
```

这样做的好处:
- **LLM 视角**:返回的是结构化 JSON,易于在后续 Action 中引用
- **编排器视角**:可以反序列化为 `List[Finding]`,直接合并进 `ReviewReport`
- **测试视角**:`_analyze` 是纯函数,易于单元测试

### 4.3 关键工具:`BugPatternTool` 内置规则示例

V1 至少实现以下 10 条**确定性 bug 检测规则**(不依赖 LLM):

| ID | 规则 | 严重级别 |
|---|---|---|
| BP001 | 可变默认参数 (`def f(x=[])`) | error |
| BP002 | 裸 `except:` 不指定异常类型 | warning |
| BP003 | `== None` / `!= None` (应用 `is`) | warning |
| BP004 | 循环里调用 `len()` 作为终止条件 | info |
| BP005 | 函数嵌套层数 > 4 | warning |
| BP006 | `print` 出现在非 `__main__` 模块 | info |
| BP007 | 未使用的局部变量 | info |
| BP008 | 函数参数数 > 7 | warning |
| BP009 | `eval` / `exec` 调用 | error |
| BP010 | 同名变量 shadowing 内建 (`list = [...]`) | warning |

> 这部分是项目的**亮点之一** —— 通过 AST 遍历实现,精确、零误报、可解释,正好补足教程示例缺失的部分。

---

## 五、编排层:`ReviewOrchestrator` 工作流

### 5.1 推理范式选型

| 范式 | 适用 | 选用建议 |
|---|---|---|
| SimpleAgent | 单轮、无需工具循环 | ❌ 不够 |
| ReActAgent | 多轮思考-工具-观察 | ✅ **V1 选用** |
| Plan-and-Solve | 先规划再执行 | 可选,V2 升级路径 |

**理由**:代码审查天然是"先看结构 → 再针对性深挖"的多轮过程,ReAct 的"Thought-Action-Observation"循环非常契合。

### 5.2 标准工作流

```
ReviewRequest
    │
    ▼
[预处理]
    · 读取/解码代码
    · 识别语言,做最简语法可解析校验
    · 决定本次启用的工具子集
    │
    ▼
[确定性扫描阶段]   ← 不调用 LLM,先用工具引擎跑一遍
    并行 (或串行) 调用:
      StructureTool  →  metrics + Finding[]
      StyleTool      →  Finding[]
      BugPatternTool →  Finding[]
      SecurityTool   →  Finding[]
      ComplexityTool →  Finding[]
      DocstringTool  →  Finding[]
      DuplicateTool  →  Finding[]
    │
    ▼
[去重 & 排序]
    · 按 (file, line, rule_id) 去重
    · 按 severity 降序、行号升序
    │
    ▼
[LLM 语义审查阶段]  ← ReActAgent 上场
    Agent 接到提示:
      "以下是确定性工具产出的 N 条 finding,请你:
       1. 用 code_analysis 工具复核结构
       2. 针对没有被工具覆盖的语义问题
          (如逻辑错误、命名是否符合业务语义)
          补充新的 finding (JSON 格式)
       3. 给出综合 summary"
    │
    ▼
[聚合]
    机器 findings + LLM findings → 统一 ReviewReport
    │
    ▼
[渲染]
    通过 Jinja2 模板渲染 Markdown
    可选:输出 JSON 供 CI 消费
    │
    ▼
ReviewReport (落盘到 outputs/)
```

### 5.3 为什么要"先工具、后 LLM"?

- **省 token**:LLM 只看汇总后的 finding,不重复做 ruff 已经做过的事
- **抗幻觉**:LLM 有了基线事实,不容易瞎编"第 42 行有 SQL 注入"
- **可降级**:即使 LLM 不可用,也能返回纯静态分析结果

---

## 六、目录结构

按毕设规范 (`Co-creation-projects/{user}-CodeReviewAgent/`):

```
my-CodeReviewAgent/
├── README.md                        # 项目门面 (毕设要求)
├── requirements.txt                 # 依赖 (毕设要求)
├── main.ipynb                       # 主演示 Notebook (毕设要求)
├── .env.example                     # API key 模板
├── .gitignore
├── pyproject.toml                   # 可选: 让源码可 pip install -e .
│
├── src/
│   └── code_review_agent/
│       ├── __init__.py
│       │
│       ├── schemas.py               # Finding / ReviewRequest / ReviewReport
│       │
│       ├── orchestrator.py          # ReviewOrchestrator 主类
│       │
│       ├── agent.py                 # 构建 ReActAgent + system_prompt
│       │
│       ├── tools/                   # ③ 工具层
│       │   ├── __init__.py
│       │   ├── base.py              # BaseReviewTool
│       │   ├── structure_tool.py
│       │   ├── style_tool.py
│       │   ├── bug_pattern_tool.py
│       │   ├── security_tool.py
│       │   ├── complexity_tool.py
│       │   ├── docstring_tool.py
│       │   └── duplicate_tool.py
│       │
│       ├── engines/                 # ④ 引擎层
│       │   ├── __init__.py
│       │   ├── ast_engine.py        # AST 遍历辅助
│       │   ├── rule_engine.py       # 加载 rules.yaml 并执行
│       │   └── external/            # 第三方工具包装
│       │       ├── ruff_wrapper.py
│       │       ├── bandit_wrapper.py
│       │       └── radon_wrapper.py
│       │
│       ├── rendering/               # 报告渲染
│       │   ├── __init__.py
│       │   ├── markdown_renderer.py
│       │   ├── json_renderer.py
│       │   └── templates/
│       │       └── report.md.j2
│       │
│       ├── config/                  # ⑤ 数据层
│       │   ├── __init__.py
│       │   ├── rules.yaml           # 自定义规则配置
│       │   └── settings.py          # LLM/超时/严重级别阈值
│       │
│       └── cli.py                   # 命令行入口 (python -m code_review_agent ...)
│
├── data/
│   └── sample_code.py               # 演示用问题代码 (毕设要求)
│
├── outputs/
│   ├── review_report.md             # 演示报告 (毕设要求)
│   └── review_report.json
│
├── tests/                           # 单元测试 (亮点!)
│   ├── test_bug_pattern_tool.py
│   ├── test_style_tool.py
│   ├── test_orchestrator.py
│   └── fixtures/
│       ├── good_code.py
│       └── bad_code.py
│
└── docs/
    ├── ARCHITECTURE.md              # 本文件
    ├── RULES.md                     # 规则文档
    └── images/                      # 流程图截图
```

---

## 七、技术栈

| 维度 | 选型 | 说明 |
|---|---|---|
| Agent 框架 | `hello-agents[all]>=0.2.7` | 教程要求 |
| Agent 范式 | `ReActAgent` | 多轮工具调用 |
| LLM | `Qwen2.5-72B-Instruct` (ModelScope) 或任意 OpenAI 兼容 API | 沿用教程默认 |
| AST 解析 | 标准库 `ast` | 零依赖 |
| 风格检查 | `ruff>=0.4` | 比 flake8 快 100x |
| 安全扫描 | `bandit>=1.7` | 业界标准 |
| 复杂度 | `radon>=6.0` | 圈复杂度 + 可维护性指数 |
| 模板 | `Jinja2` | 渲染 Markdown |
| 配置 | `pydantic` + `PyYAML` | 类型安全的 schema |
| 测试 | `pytest` | 单元测试 |
| Notebook | `jupyterlab` | 演示载体 |

**`requirements.txt` 雏形**:

```txt
hello-agents[all]>=0.2.7
ruff>=0.4.0
bandit>=1.7.0
radon>=6.0.0
jinja2>=3.1.0
pydantic>=2.0.0
pyyaml>=6.0
python-dotenv>=1.0.0
pytest>=7.0.0
```

---

## 八、关键设计决策与权衡

| # | 决策 | 选择 | 权衡 |
|---|---|---|---|
| D1 | Agent 范式 | ReAct | 多轮调用 vs 实现复杂度 |
| D2 | 静态分析 | 集成 ruff/bandit 而非自研 | 站在巨人肩膀 vs "亮点不够" → 通过自写 `BugPatternTool` 规则补强亮点 |
| D3 | 工具间通信 | 统一 `Finding` JSON | 强约定,牺牲一点灵活性,换可组合性 |
| D4 | LLM 角色 | 仅做"语义补充审查 + 总结",不做基础静态分析 | 控成本、抗幻觉 |
| D5 | 多语言 | V1 只 Python | 收敛范围,确保按时完工 |
| D6 | 输入模式 | 同时支持 `file` / `snippet` / `diff`,但 V1 仅打磨 `file` 和 `snippet` | `diff` 留 V2 |
| D7 | 报告格式 | Markdown + JSON 双输出 | Markdown 给人看,JSON 给 CI 消费 |
| D8 | 配置 | YAML 规则文件 | 让评审能"调整严格度",体现工程化 |

---

## 九、分阶段实施路线 (建议 2 周完成)

### Week 1 — 骨架打通

- **Day 1**: 建项目骨架,定义 `Finding` / `ReviewRequest` / `ReviewReport`
- **Day 2**: 实现 `StructureTool` + `StyleTool` (ruff 封装) + `BaseReviewTool`
- **Day 3**: 实现 `BugPatternTool` 的 BP001~BP005
- **Day 4**: 实现 `SecurityTool` (bandit) + `ComplexityTool` (radon)
- **Day 5**: 实现 `Orchestrator` 串起所有工具,跑通"无 LLM 的纯静态审查"

### Week 2 — 智能化与打磨

- **Day 6**: 接入 `ReActAgent`,写 `system_prompt`,完成 LLM 阶段
- **Day 7**: 实现 `MarkdownRenderer` + Jinja2 模板
- **Day 8**: 补齐 `BugPatternTool` BP006~BP010 + `DuplicateTool` + `DocstringTool`
- **Day 9**: 编写 `main.ipynb`,准备 `sample_code.py` 演示数据
- **Day 10**: 写单元测试,补 README,录制演示截图

---

## 十、未来扩展点 (写进 README 的"未来计划")

- 🔮 **多语言**: 用 `tree-sitter` 替换 `ast`,扩展 JS/TS/Go
- 🔮 **diff 审查**: 接入 `git diff`,只审查变更行,适配 PR 场景
- 🔮 **Auto-fix**: 调用 `ruff --fix` / LLM 生成 patch
- 🔮 **CI 集成**: GitHub Action workflow,在 PR 上自动评论
- 🔮 **Web UI**: FastAPI + 简单前端,拖拽上传代码看报告
- 🔮 **历史对比**: 接入 HelloAgents 的 Memory 模块,记录同一项目历次结论变化
- 🔮 **多 Agent 协作**: 拆成"风格 Agent / 安全 Agent / 性能 Agent",最后由一个"主审 Agent"汇总,呼应教程多智能体主题

---

## 十一、为什么这套架构能拿到毕设高分?

照着毕设评审标准对一下:

| 评分项 | 本架构如何体现 |
|---|---|
| **实用性** | 解决真实痛点,产出物可在 CI 中使用 |
| **完整性** | 5 层架构 + 7 个工具 + 双格式报告 + 单元测试 |
| **框架使用** | 用了 `ReActAgent` + `ToolRegistry` + `Tool` + `HelloAgentsLLM`,核心组件全覆盖 |
| **创新点** | (a) 工具 + LLM 分阶段融合,抗幻觉; (b) `BugPatternTool` 10 条自研规则; (c) YAML 可配置规则集 |
| **工程化** | 分层、Schema、模板、测试、CI 友好,远超教程示例 |
| **文档** | ARCHITECTURE.md + RULES.md + README.md,层次清晰 |

---

> **下一步建议**:确认这套架构后,我们可以按 Day 1 的内容,先把 `schemas.py` 和项目骨架敲出来 ——
> 然后用 TDD 的方式,一个工具一个工具往里加。
