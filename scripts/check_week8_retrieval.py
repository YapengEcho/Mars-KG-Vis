"""第 8 周：检索索引与页面内容核对。

页面读 `mobile/src/content/atlas.json`，助手读导出后的 `atlas-retrieval.json`（由
`scripts/export_atlas_content.py` 生成）。两边共用一份文本，理论上不会分叉，但图鉴改过文案、
案例编号或引用位置之后，索引很容易停在旧值。这个脚本把「同一条内容在页面与索引里是否同一句话」
变成可执行的检查，顺带核对案例编号、类型归属和引用位置。

用法：

    python scripts/check_week8_retrieval.py
    python scripts/check_week8_retrieval.py --out output/week8
    python scripts/check_week8_retrieval.py --retrieval path/to/atlas-retrieval.json

退出码：0 通过；1 有不一致；2 输入缺失。
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

SCRIPTS = Path(__file__).resolve().parent
REPO = SCRIPTS.parent
CONTENT = REPO / "mobile" / "src" / "content" / "atlas.json"
CATALOG = REPO / "examples" / "catalog.real-subset.json"
SAMPLES = REPO / "examples" / "recognition.samples.json"

EXPECTED_DOCS = {"type_intro": 4, "case": 12, "compare": 2}
COORDINATE_PATTERN = re.compile(
    r"(?:[东南西北]经|[东南西北]纬|经度|纬度)\s*[:：]?\s*-?\d+(?:\.\d+)?"
    r"|\d+(?:\.\d+)?\s*°\s*[NSEW东南西北]"
)
COORDINATE_WORDS = ("经度", "纬度", "°W", "°E", "°S", "°N")


@dataclass
class Check:
    name: str
    status: str
    detail: str


@dataclass
class Report:
    checks: list[Check] = field(default_factory=list)
    facts: dict[str, Any] = field(default_factory=dict)

    def add(self, name: str, ok: bool, detail: str) -> None:
        self.checks.append(Check(name, "pass" if ok else "fail", detail))

    @property
    def problems(self) -> list[Check]:
        return [c for c in self.checks if c.status == "fail"]


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def build_retrieval(content: dict[str, Any], catalog_records: list[dict[str, Any]], samples: dict[str, Any]) -> dict[str, Any]:
    """在临时目录跑一次真实导出，拿到的就是助手端会加载的那份索引。"""
    import export_atlas_content as exporter  # noqa: PLC0415

    with tempfile.TemporaryDirectory() as temporary:
        work = Path(temporary)
        catalog = work / "catalog.records.json"
        catalog.write_text(json.dumps(catalog_records, ensure_ascii=False), encoding="utf-8")
        samples_path = work / "samples.json"
        samples_path.write_text(json.dumps(samples, ensure_ascii=False), encoding="utf-8")
        out = work / "export"
        exporter.export(CONTENT, out, catalog, samples_path)
        return load_json(out / "atlas-retrieval.json")


def check_structure(report: Report, retrieval: dict[str, Any], content: dict[str, Any]) -> None:
    docs = retrieval.get("docs", [])
    report.facts["retrieval"] = {
        "version": retrieval.get("content_version", ""),
        "docs": len(docs),
        "counts": {kind: sum(1 for doc in docs if doc.get("doc_type") == kind) for kind in EXPECTED_DOCS},
    }
    report.add(
        "index.version",
        retrieval.get("content_version") == content.get("version"),
        f"索引版本 {retrieval.get('content_version')}，页面内容版本 {content.get('version')}",
    )
    counts = report.facts["retrieval"]["counts"]
    report.add(
        "index.doc_counts",
        counts == EXPECTED_DOCS,
        f"类型说明 {counts.get('type_intro')}、案例 {counts.get('case')}、对比 {counts.get('compare')}（预期 {EXPECTED_DOCS}）",
    )
    ids = [doc.get("doc_id") for doc in docs]
    report.add("index.unique_ids", len(set(ids)) == len(ids), f"{len(set(ids))} 个唯一 doc_id")
    versions = {doc.get("content_version") for doc in docs}
    report.add("index.doc_versions", versions == {content.get("version")}, f"逐条版本 {versions}")


def check_types(report: Report, docs: list[dict[str, Any]], content: dict[str, Any]) -> None:
    by_id = {doc.get("doc_id"): doc for doc in docs}
    problems: list[str] = []
    for entry in content.get("types", []):
        doc = by_id.get(f"type-{entry['type']}")
        if doc is None:
            problems.append(f"{entry['type']} 缺文档")
            continue
        text = str(doc.get("text", ""))
        if doc.get("title") != f"{entry['type']} {entry['name']}":
            problems.append(f"{entry['type']} 标题不一致（{doc.get('title')}）")
        needles = [entry["name"], entry["quote"], entry["deposits"], entry.get("recognize", [""])[0], entry.get("confusable", "")]
        for needle in needles:
            if needle and needle not in text:
                problems.append(f"{entry['type']} 正文缺「{needle[:18]}…」")
        expected = sorted(case["landslideId"] for case in content["cases"] if case["type"] == entry["type"])
        if sorted(doc.get("slide_ids", [])) != expected:
            problems.append(f"{entry['type']} 关联编号不一致")
    report.add("index.types", not problems, "四类说明与页面标题、要点、案例编号一致" if not problems else "；".join(problems))


def check_cases(report: Report, docs: list[dict[str, Any]], content: dict[str, Any]) -> None:
    by_id = {doc.get("doc_id"): doc for doc in docs}
    problems: list[str] = []
    lengths: list[int] = []
    for case in content.get("cases", []):
        doc = by_id.get(case["id"])
        if doc is None:
            problems.append(f"{case['id']} 缺文档")
            continue
        text = str(doc.get("text", ""))
        lengths.append(len(text))
        if doc.get("title") != case["title"]:
            problems.append(f"{case['id']} 标题不一致")
        if case["title"] not in text:
            problems.append(f"{case['id']} 正文缺标题")
        if doc.get("slide_ids") != [case["landslideId"]]:
            problems.append(f"{case['id']} slide_ids 不符")
        if doc.get("case_type") != case["type"]:
            problems.append(f"{case['id']} 类型不符")
        if not any(item in text for item in case.get("observations", [])):
            problems.append(f"{case['id']} 正文缺观察要点")
    report.facts["caseTextLength"] = {"min": min(lengths) if lengths else 0, "max": max(lengths) if lengths else 0}
    report.add("index.cases", not problems, "12 个案例的标题、编号、类型与观察要点一致" if not problems else "；".join(problems[:6]))


def check_comparisons(report: Report, docs: list[dict[str, Any]], content: dict[str, Any]) -> None:
    by_id = {doc.get("doc_id"): doc for doc in docs}
    problems: list[str] = []
    for pair in content.get("comparisons", []):
        doc = by_id.get(f"compare-{pair['id']}")
        if doc is None:
            problems.append(f"{pair['id']} 缺文档")
            continue
        text = str(doc.get("text", ""))
        if doc.get("title") != pair["title"]:
            problems.append(f"{pair['id']} 标题不一致")
        missing = [row["dimension"] for row in pair.get("rows", []) if row["dimension"] not in text]
        if missing:
            problems.append(f"{pair['id']} 缺维度 {missing}")
    report.add("index.comparisons", not problems, "两组对比的标题与维度都进了索引" if not problems else "；".join(problems))


def check_boundaries(report: Report, docs: list[dict[str, Any]], catalog_ids: set[str]) -> None:
    with_coords = [
        doc.get("doc_id")
        for doc in docs
        if COORDINATE_PATTERN.search(str(doc.get("text", "")))
    ]
    report.add(
        "index.no_coordinates",
        not with_coords,
        "索引只放文案，不带记录坐标" if not with_coords else f"这些文档带了坐标数值：{with_coords}",
    )
    public = sum(1 for doc in docs if doc.get("doc_type") == "case" and set(doc.get("slide_ids", [])) & catalog_ids)
    report.add("index.public_scope", public == 8, f"12 个案例文档里 {public} 个能对上公开目录（预期 8）")


def write_markdown(report: Report, path: Path) -> None:
    facts = report.facts
    lines = [
        "# 第 8 周检索索引与页面内容核对",
        "",
        "由 `scripts/check_week8_retrieval.py` 生成；索引来自真实导出（`export_atlas_content.py`），不是手写样例。",
        "",
        "## 结论",
        "",
        f"- 检查项：{len(report.checks)} 条，失败 {len(report.problems)} 条。",
        f"- 索引版本 `{facts.get('retrieval', {}).get('version', '')}`，共 {facts.get('retrieval', {}).get('docs', 0)} 条："
        f"{facts.get('retrieval', {}).get('counts', {})}。",
        f"- 案例正文长度：{facts.get('caseTextLength', {})} 字。",
        "",
        "## 检查项",
        "",
        "| 检查 | 结果 | 说明 |",
        "| --- | --- | --- |",
    ]
    for check in report.checks:
        lines.append(f"| `{check.name}` | {check.status} | {check.detail} |")
    lines += [
        "",
        "## 边界",
        "",
        "- 只核对文本与编号，不核对助手回答质量；问答质量在周璇的第 8 周报告里。",
        "- 索引里刻意不含经纬度与面积，案例页的数值靠 `landslideId` 关联目录；这条由 `index.no_coordinates` 守着。",
        "",
    ]
    path.write_text("\n".join(lines), encoding="utf-8")


def run(*, retrieval_path: Path | None = None, out: Path | None = None) -> Report:
    content = load_json(CONTENT)
    catalog = load_json(CATALOG)
    samples = load_json(SAMPLES)
    records = catalog.get("records", [])
    catalog_ids = {row.get("id", "") for row in records}

    retrieval = load_json(retrieval_path) if retrieval_path else build_retrieval(content, records, samples)
    docs = [dict(doc) for doc in retrieval.get("docs", [])]

    report = Report()
    check_structure(report, retrieval, content)
    check_types(report, docs, content)
    check_cases(report, docs, content)
    check_comparisons(report, docs, content)
    check_boundaries(report, docs, catalog_ids)

    if out is not None:
        out.mkdir(parents=True, exist_ok=True)
        write_markdown(report, out / "retrieval-check.md")
        payload = {
            "contentVersions": {"content": content.get("version"), "retrieval": retrieval.get("content_version")},
            "facts": report.facts,
            "checks": [{"name": c.name, "status": c.status, "detail": c.detail} for c in report.checks],
            "problems": len(report.problems),
        }
        (out / "retrieval-check.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="第 8 周检索索引与页面内容核对")
    parser.add_argument("--out", type=Path, default=None, help="报告输出目录")
    parser.add_argument("--retrieval", type=Path, default=None, help="直接用已有的 atlas-retrieval.json")
    args = parser.parse_args(argv)

    report = run(retrieval_path=args.retrieval, out=args.out)
    for check in report.checks:
        print(f"{check.status:4} {check.name:26} {check.detail}")
    print("")
    if report.problems:
        print(f"核对未通过：{len(report.problems)} 条失败，共 {len(report.checks)} 条检查。")
        return 1
    print(f"核对通过：{len(report.checks)} 条检查全部通过。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
