"""Replay fixed questions on the course service. Only print the acceptance table."""
import json
import re
import time
from urllib.request import Request, urlopen

URL = "https://alanspace.cn/mars/api/agent/chat"
VERSION = "geomars-reference-20261120"
TYPES = {"SL": ("滑移型", 1787), "SP": ("滑塌型", 321), "FL": ("流动型", 50), "CL": ("复合型", 813)}


def questions():
    yield "你好", "你好", None
    yield "定位一个滑坡", "编号", "empty"
    yield "滑坡数量统计", "2971", "total"
    yield "有哪些滑坡", "2971", "list"
    for code, (name, n) in TYPES.items():
        yield name + "有多少条", str(n), "count:" + code
        yield code + "有哪些", str(n), "list:" + code
    for q, n in [("定位 493 号滑坡", 493), ("找一下滑坡 482", 482),
                 ("帮我找到505号滑坡", 505), ("#528", 528)]:
        yield q, str(n), "locate"
    yield "定位 999999 号滑坡", "未找到", "empty"
    yield "火星滑坡分哪几类", "滑移型", "overview"
    yield "四类和六类有什么区别", "跨天体", "compare"
    yield ["定位一个滑坡", "493"], "493", "locate"


def check(response, word, kind):
    answer = response["answer"].replace(",", "")
    rows, actions = response["records"], response["actions"]
    refs = {item["refId"] for item in response["citations"]}
    if response["version"] != VERSION or response["status"] != "ok" or word not in answer:
        return False
    if kind == "total" or (kind and kind.startswith(("count:", "list"))):
        if not re.search(rf"(?<!\d){word}\s*条", answer):
            return False
    if kind == "empty":
        return not rows and not actions
    if kind == "total":
        return all(re.search(rf"{name}\s*{n}\s*条", answer) for name, n in TYPES.values())
    if kind == "locate":
        return (len(rows) == 1 and str(rows[0]["sourceId"]) == word and rows[0]["id"] in refs
                and TYPES[rows[0]["type"]][0] in answer
                and any(a["type"] == "locate" and a["slideId"] == rows[0]["id"] for a in actions))
    if kind in ("overview", "compare"):
        return ("doc-overview" in refs and (kind != "compare" or "doc-six-types" in refs)
                and all(k in answer and name in answer for k, (name, _) in TYPES.items()))
    if kind and kind.startswith("count:"):
        return TYPES[kind[-2:]][0] in answer
    if kind and kind.startswith("list"):
        # 同一来源的卡片共用一条引用，按来源核对，不假设引用指向首条记录。
        ids = {r["id"] for r in rows}
        sources = {(r["source"]["title"], r["source"].get("url")) for r in rows}
        cited = {(ref["title"], ref.get("url")) for ref in response["citations"]}
        return (len(ids) == len(rows) == 5 and refs <= ids and sources == cited
                and (kind == "list" or all(r["type"] == kind[-2:] for r in rows)))
    return True


def run():
    failed = 0
    print("序号 问题 目录版本 结果 记录数 引用数 动作数")
    for i, (q, word, kind) in enumerate(questions(), 1):
        history = []
        ok = True
        prompts = q if isinstance(q, list) else [q]
        for prompt in prompts:
            time.sleep(1.5)
            history.append({"role": "user", "content": prompt})
            req = Request(URL, data=json.dumps({"messages": history}).encode(),
                          headers={"Content-Type": "application/json"})
            with urlopen(req, timeout=30) as http:
                data = json.load(http)
            if len(history) == 1 and len(prompts) > 1:
                ok = check(data, "编号", "empty")
            history.append({"role": "assistant", "content": data["answer"]})
        ok = ok and check(data, word, kind)
        failed += int(not ok)
        print(i, " → ".join(prompts), data.get("version"), "通过" if ok else "未通过",
              len(data["records"]), len(data["citations"]), len(data["actions"]), flush=True)
    return int(failed > 0)


if __name__ == "__main__":
    raise SystemExit(run())
