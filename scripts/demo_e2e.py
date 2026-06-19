"""
端到端演示:Orchestrator (V1 静态) + Agent (V2 LLM 语义补充)
"""
import sys
from pathlib import Path

# 让脚本可以直接 python scripts/demo_e2e.py 跑
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from dotenv import load_dotenv
load_dotenv()  # 关键:加载 .env,否则 HelloAgentsLLM 读不到 LLM_MODEL_ID

from code_review_agent.orchestrator import ReviewOrchestrator
from code_review_agent.agent import llm_semantic_review
from code_review_agent.schemas import ReviewRequest


SAMPLE = '''
import os

def add_item(item, items=[]):    # 故意:可变默认参数
    items.append(item)
    return items

def get_user(uid):               # 故意:SQL 注入 + 缺 docstring
    sql = "SELECT * FROM users WHERE id=" + str(uid)
    return db.query(sql)

def process(data):               # 故意:无异常处理
    return data["key"] * 2
'''


def main():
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


if __name__ == "__main__":
    main()
