"""
sample_code.py —— 演示样本(故意写满各类问题,触发 4 个工具的规则)

问题一览:
  - 可变默认参数 (BP001)
  - 裸 except      (BP002)
  - == None        (BP003)
  - 硬编码密码     (B105)
  - SQL 字符串拼接 (B608)
  - eval 调用      (B307)
  - pickle 反序列化(B301)
  - 弱加密 MD5     (B324)
  - 缺 docstring   (LLM 语义补充)
  - 长行 / 多 import (ruff)
  - 嵌套过深 / 函数过长 (StructureTool)
"""

import os, sys, json, pickle, hashlib


def add_item(item, items=[]):       # BP001 可变默认参数
    items.append(item)
    return items


def get_user(uid):                  # 缺 docstring (LLM 会报)
    if uid == None:                 # BP003 == None
        return None
    try:
        sql = "SELECT * FROM users WHERE id=" + str(uid)   # B608 SQL 注入
        return db.query(sql)
    except:                          # BP002 裸 except
        pass


def login(user, pwd):
    password = "admin123"            # B105 硬编码密码
    return user == pwd


def calc(expr):                      # B307 eval 不安全
    # 警告:eval() 是安全工具的【故意反面教材】,真实代码严禁使用
    return eval(expr)


def load(data):                      # B301 pickle 不安全反序列化
    # 警告:pickle.loads() 是安全工具的【故意反面教材】,真实代码严禁对不可信数据使用
    return pickle.loads(data)


def hash_pwd(p):                     # B324 MD5 弱加密
    return hashlib.md5(p.encode()).hexdigest()


def deeply_nested(x):                # ST003 嵌套过深
    if x > 0:
        for i in range(x):
            if i % 2 == 0:
                while i < 10:
                    if i == 5:
                        return i
    return 0


def long_function_with_many_things_that_does_too_much_per_thing_in_a_single_function_block_for_demonstration_purposes():
    a = 1
    b = 2
    c = 3
    d = 4
    e = 5
    f = 6
    g = 7
    h = 8
    i = 9
    j = 10
    k = 11
    l = 12
    m = 13
    n = 14
    o = 15
    p = 16
    q = 17
    r = 18
    s = 19
    t = 20
    u = 21
    v = 22
    w = 23
    x = 24
    y = 25
    z = 26
    return a + b + c + d + e + f + g + h + i + j + k + l + m + n + o + p + q + r + s + t + u + v + w + x + y + z
