"""
SecurityTool —— 安全漏洞扫描工具 (集成 bandit)。

bandit 是 OpenStack 出品的 Python 安全扫描器,专门检测常见安全反模式:
  - 硬编码密码 / 凭证泄漏
  - SQL 注入风险(字符串拼接)
  - 不安全函数调用 (eval / exec / os.system)
  - 弱加密算法 (md5 / sha1)
  - 反序列化漏洞 (pickle / yaml.load)

【bandit 原生 JSON 字段对照】
  test_id          → 我们的 rule_id           (例 "B608")
  issue_severity   → 我们的 severity          ("HIGH"/"MEDIUM"/"LOW" → error/warning/info)
  issue_confidence → 暂忽略(纳入未来 metrics)
  issue_cwe        → 拼进 message            (例 "[CWE-89] ...")
  line_number      → 我们的 line
  filename         → 我们的 file
  issue_text       → 我们的 message
"""

import json
import subprocess
import tempfile
from pathlib import Path
from typing import List

from ..schemas import Severity
from ..schemas import Finding
from .base import BaseReviewTool


# bandit 的 severity 字符串 → 我们 Severity 的映射
_SEVERITY_MAP: dict = {
    "HIGH": "error",
    "MEDIUM": "warning",
    "LOW": "info",
}


class SecurityTool(BaseReviewTool):
    """包装 bandit 做安全漏洞扫描。"""

    category = "security"

    def __init__(self):
        super().__init__(
            name="security_scan",
            description="用 bandit 扫描 Python 代码的安全漏洞(SQL 注入、硬编码密码、不安全函数、弱加密等)",
        )

    def _analyze(self, code: str, file: str) -> List[Finding]:
        bandit_json = self._run_bandit(code, file)
        return self._parse_bandit_output(bandit_json, file)

    # ------------------------------------------------------------
    # 辅助方法
    # ------------------------------------------------------------
    def _run_bandit(self, code: str, file: str) -> str:
        """
        调用 bandit 子进程,返回 stdout(JSON 字符串)。

        bandit 不支持从 stdin 直接读(也没有 --stdin-display-name 这类参数),
        所以把 code 写到临时文件,让 bandit 扫描,再删掉。
        """
        # 临时文件路径:用 file 的扩展名,这样 bandit 能识别成 Python
        suffix = Path(file).suffix or ".py"
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=suffix, delete=False, encoding="utf-8"
        ) as tmp:
            tmp.write(code)
            tmp_path = tmp.name

        try:
            result = subprocess.run(
                ["bandit", "-f", "json", tmp_path],
                capture_output=True,
                text=True,
            )
        finally:
            Path(tmp_path).unlink(missing_ok=True)  # 删临时文件

        # bandit 退出码: 0=无问题, 1=有安全问题但跑完了, 其他=真错误
        if result.returncode not in (0, 1):
            raise RuntimeError(f"bandit 异常退出: {result.stderr.strip()}")
        return result.stdout

    @staticmethod
    def _parse_bandit_output(bandit_json: str, file: str) -> List[Finding]:
        """
        把 bandit 的 JSON 输出转成 List[Finding]。

        bandit 输出结构:
          {
            "results": [
              {
                "test_id": "B608",
                "issue_severity": "MEDIUM",
                "issue_cwe": {"id": 89, "link": "..."},
                "line_number": 14,
                "filename": "demo.py",
                "issue_text": "Possible SQL injection..."
              }
            ],
            ...
          }
        """
        if not bandit_json.strip():
            return []

        data = json.loads(bandit_json)
        results = data.get("results", [])
        findings: List[Finding] = []

        for r in results:
            # severity 转换:HIGH→error, MEDIUM→warning, LOW→info
            raw_sev = r.get("issue_severity", "MEDIUM")
            severity: Severity = _SEVERITY_MAP.get(raw_sev.upper(), "warning")

            # CWE 信息拼进 message 前缀
            cwe = r.get("issue_cwe", {})
            cwe_prefix = f"[CWE-{cwe.get('id', '?')}] " if cwe else ""

            findings.append(Finding(
                rule_id=r.get("test_id", "BANDIT_UNKNOWN"),
                category="security",
                severity=severity,
                file=file,
                line=r.get("line_number", 1),
                message=cwe_prefix + r.get("issue_text", ""),
                source="bandit",
            ))

        return findings


# ============================================================
# 学习用:直接 python security_tool.py 体验
# ============================================================
# 注意:下面的 sample 中 eval() 和 pickle.loads() 是【故意写出的反面教材】,
#       用作 security_tool 的测试样本,展示 bandit 如何识别这些不安全模式。
#       真实项目代码严禁使用 eval/pickle.loads 处理不可信数据。
if __name__ == "__main__":
    sample = '''
import hashlib
import pickle

# 硬编码密码
DB_PASSWORD = "admin123"

# SQL 注入风险
def login(user, pwd):
    sql = "SELECT * FROM users WHERE name='" + user + "'"
    return query(sql)

# eval 不安全
def calc(expr):
    return eval(expr)

# pickle 不安全反序列化
def load(data):
    return pickle.loads(data)

# 弱加密
def hash_pwd(p):
    return hashlib.md5(p.encode()).hexdigest()
'''

    tool = SecurityTool()
    try:
        result = tool.run({"code": sample, "file": "demo.py"})
        print(result)
    except Exception as e:
        print(f"❌ 运行失败: {type(e).__name__}: {e}")
        print("提示:先 pip install bandit")
