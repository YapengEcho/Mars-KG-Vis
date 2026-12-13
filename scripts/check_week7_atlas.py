"""第 7 周：图鉴与图表核对。

两件事：

1. 图鉴：四类说明、12 个案例、两组对比是否同一版本（`atlas.json` 的 version），
   案例编号、类型归属、引用页码与公开预览是否对得上。
2. 图表：页面上的四张图（类型占比、纬度分布、经纬网格、面积累计）显示的计数
   是否与公开样例数据一致——脚本用公开样例独立重算一遍，再与页面读数比对。

页面读数写在 `PAGE` 常量里，来源是 2026-12-06 用 `scripts/cdp_screenshot.py`
在 430×932 视口截的 `#/statistics`（见 `docs/week7/atlas-review.md`）。它们不是
从脚本算出来的，所以脚本算错或页面显示错都能被这一层比较发现。

用法：

    python scripts/check_week7_atlas.py
    python scripts/check_week7_atlas.py --out output/week7 --handoff <交接包目录>

退出码：0 全部通过；1 有失败项；2 缺少输入文件。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

SCRIPTS = Path(__file__).resolve().parent
REPO = SCRIPTS.parent
CATALOG = REPO / "examples" / "catalog.real-subset.json"
CONTENT = REPO / "mobile" / "src" / "content" / "atlas.json"
SAMPLES = REPO / "examples" / "recognition.samples.json"
SAMPLE_ROOT = REPO / "mobile" / "public"
DEFAULT_HANDOFF = Path(r"D:\python_project\teng_jiajie_week1_20261024")

# 页面读数（#/statistics，430×932，公开样例 8 条）。
PAGE = {
    "records": 8,
    "total_area_km2": 595.6,
    "mean_area_km2": 74.4,
    "type_shares": {"SL": 25.0, "SP": 25.0, "FL": 25.0, "CL": 25.0},
    "latitude_bands": [0, 0, 8, 0, 0, 0],
    "grid_peak": {"longitude": "-90..-80", "latitude": "-10..0", "count": 4},
    "area_threshold_km2": 20.54,
    "area_at_threshold": 4,
    "area_share_percent": 50,
}

GRID_CELL = 10
LATITUDE_BAND = 30
CASE_TITLE_TAIL = re.compile(r"·\s*ls_\d{4}$")
CASE_ID = re.compile(r"^case-ls-\d{4}$")
LANDSLIDE_ID = re.compile(r"^ls_\d{4}$")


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


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def round_half_up(value: float, digits: int = 1) -> float:
    factor = 10**digits
    return math.floor(value * factor + 0.5) / factor


def type_shares(records: list[dict[str, Any]]) -> dict[str, float]:
    total = len(records)
    shares: dict[str, float] = {}
    for record in records:
        shares[record["type"]] = shares.get(record["type"], 0.0) + 1.0
    return {key: round_half_up(count / total * 100) for key, count in shares.items()}


def latitude_band(latitude: float) -> int:
    """30° 一带，从 90°S 起编号 0..5（与页面图例顺序一致）。"""
    index = int((latitude + 90) / LATITUDE_BAND)
    return min(int(180 / LATITUDE_BAND) - 1, max(0, index))


def latitude_counts(records: list[dict[str, Any]]) -> list[int]:
    counts = [0] * int(180 / LATITUDE_BAND)
    for record in records:
        counts[latitude_band(record["latitude"])] += 1
    return counts


def grid_peak(records: list[dict[str, Any]]) -> dict[str, Any]:
    """10°×10° 网格里点数最多的一格。

    按组件的索引顺序（纬度行从北往南编号，行内自西向东）取第一个最大值，
    与 `CatalogInsightCharts.vue` 的 `reduce` 行为一致；并列时不会挑到东侧那格。
    """
    columns = int(360 / GRID_CELL)
    rows = int(180 / GRID_CELL)
    counts = [0] * (columns * rows)
    for record in records:
        column = min(columns - 1, math.floor((record["longitude"] + 180) / GRID_CELL))
        row = min(rows - 1, math.floor((record["latitude"] + 90) / GRID_CELL))
        counts[(rows - 1 - row) * columns + column] += 1
    peak_index = 0
    for index, count in enumerate(counts):
        if count > counts[peak_index]:
            peak_index = index
    column = peak_index % columns
    row = rows - 1 - peak_index // columns
    west = column * GRID_CELL - 180
    south = row * GRID_CELL - 90
    return {
        "longitude": f"{west}..{west + GRID_CELL}",
        "latitude": f"{south}..{south + GRID_CELL}",
        "count": counts[peak_index],
        "tiedCells": sum(1 for count in counts if count == counts[peak_index]),
    }


def area_stats(records: list[dict[str, Any]], threshold: float) -> tuple[float, float, int, int]:
    areas = sorted(r["areaKm2"] for r in records if isinstance(r.get("areaKm2"), (int, float)) and r["areaKm2"] > 0)
    total = sum(areas)
    mean = total / len(areas) if areas else 0.0
    within = sum(1 for area in areas if area <= threshold + 1e-9)
    return total, mean, within, len(areas)


def check_charts(report: Report, records: list[dict[str, Any]]) -> None:
    total, mean, within, sample = area_stats(records, PAGE["area_threshold_km2"])
    shares = type_shares(records)
    bands = latitude_counts(records)
    peak = grid_peak(records)

    report.facts["charts"] = {
        "records": len(records),
        "totalAreaKm2": round(total, 1),
        "meanAreaKm2": round(mean, 1),
        "typeShares": shares,
        "latitudeBands": bands,
        "gridPeak": peak,
        "areaThresholdKm2": PAGE["area_threshold_km2"],
        "areaWithin": within,
        "areaSample": sample,
        "areaSharePercent": round_half_up(within / sample * 100) if sample else 0,
    }

    report.add(
        "charts.records",
        len(records) == PAGE["records"],
        f"公开样例 {len(records)} 条，页面「当前记录」{PAGE['records']} 条",
    )
    report.add(
        "charts.total_area",
        abs(total - PAGE["total_area_km2"]) <= 0.05,
        f"重算总面积 {total:.1f} km²，页面 {PAGE['total_area_km2']} km²",
    )
    report.add(
        "charts.mean_area",
        abs(mean - PAGE["mean_area_km2"]) <= 0.05,
        f"重算平均面积 {mean:.1f} km²，页面 {PAGE['mean_area_km2']} km²",
    )
    report.add(
        "charts.type_share",
        shares == PAGE["type_shares"],
        f"重算占比 {shares}，页面 {PAGE['type_shares']}",
    )
    report.add(
        "charts.latitude_bands",
        bands == PAGE["latitude_bands"],
        f"重算逐带计数 {bands}，页面 {PAGE['latitude_bands']}",
    )
    report.add(
        "charts.grid_peak",
        all(peak.get(key) == value for key, value in PAGE["grid_peak"].items()),
        f"重算峰值格 {peak['longitude']} · {peak['latitude']} 共 {peak['count']} 条"
        f"（{peak['tiedCells']} 格并列时页面取靠西一格）、"
        f"页面 {PAGE['grid_peak']['longitude']} · {PAGE['grid_peak']['latitude']} 共 {PAGE['grid_peak']['count']} 条",
    )
    report.add(
        "charts.area_curve",
        within == PAGE["area_at_threshold"]
        and round_half_up(within / sample * 100 if sample else 0) == PAGE["area_share_percent"],
        f"重算不超过 {PAGE['area_threshold_km2']} km² 的有 {within}/{sample} 条，"
        f"页面 {PAGE['area_at_threshold']}/{PAGE['records']} 条、{PAGE['area_share_percent']}%",
    )


def check_content(report: Report, content: dict[str, Any], catalog_ids: set[str]) -> None:
    version = content.get("version", "")
    types = content.get("types", [])
    cases = content.get("cases", [])
    comparisons = content.get("comparisons", [])
    report.facts["content"] = {
        "version": version,
        "types": len(types),
        "cases": len(cases),
        "comparisons": len(comparisons),
        "sourceDocument": content.get("sourceDocument", {}).get("id", ""),
    }

    report.add("content.version", bool(re.fullmatch(r"atlas-\d{8}-v\d+", version)), f"版本号 {version or '（空）'}")
    report.add(
        "content.types",
        len(types) == 4 and {t.get("type") for t in types} == {"SL", "SP", "FL", "CL"},
        f"{len(types)} 类：{[t.get('type') for t in types]}",
    )
    report.add("content.cases", len(cases) == 12, f"案例 {len(cases)} 条")
    report.add("content.comparisons", len(comparisons) == 2, f"对比 {len(comparisons)} 组")

    case_ids = [case.get("id", "") for case in cases]
    report.add(
        "content.case_ids",
        len(set(case_ids)) == len(case_ids) and all(CASE_ID.match(case_id) for case_id in case_ids),
        f"{len(set(case_ids))} 个唯一编号，格式 case-ls-XXXX",
    )
    report.add(
        "content.case_numbers",
        all(CASE_TITLE_TAIL.search(case.get("title", "")) for case in cases),
        "每个案例标题都以「· ls_XXXX」结尾" if all(CASE_TITLE_TAIL.search(c.get("title", "")) for c in cases) else "有标题缺少编号后缀",
    )
    report.add(
        "content.landslide_ids",
        all(LANDSLIDE_ID.match(case.get("landslideId", "")) for case in cases),
        f"编号样例 {[case.get('landslideId') for case in cases[:3]]}…",
    )

    registered: dict[str, list[str]] = {}
    for entry in types:
        for case_id in entry.get("caseIds", []):
            registered.setdefault(entry.get("type", ""), []).append(case_id)
    wanted: dict[str, list[str]] = {}
    for case in cases:
        wanted.setdefault(case.get("type", ""), []).append(case.get("id", ""))
    report.add(
        "content.case_coverage",
        all(sorted(registered.get(t, [])) == sorted(wanted.get(t, [])) for t in wanted)
        and set(wanted) == {"SL", "SP", "FL", "CL"},
        "四类的 caseIds 与案例各自 3 条一致" if all(sorted(registered.get(t, [])) == sorted(wanted.get(t, [])) for t in wanted) else "caseIds 与案例不一致",
    )
    report.add(
        "content.per_type",
        all(len(wanted.get(t, [])) == 3 for t in ["SL", "SP", "FL", "CL"]),
        f"每类 {[len(wanted.get(t, [])) for t in ['SL', 'SP', 'FL', 'CL']]} 条",
    )
    in_catalog = sorted(case["landslideId"] for case in cases if case.get("landslideId") in catalog_ids)
    report.facts["content"]["casesInPublicCatalog"] = len(in_catalog)
    report.add(
        "content.public_scope",
        len(in_catalog) == 8,
        f"12 例中 {len(in_catalog)} 例有公开目录（预期 8），其余 4 例只有文字",
    )

    citations = [c for t in types for c in t.get("citations", [])] + [
        c for pair in comparisons for c in pair.get("citations", [])
    ] + [{"locator": case.get("citationLocator", "")} for case in cases]
    bad = [c for c in citations if "页" not in str(c.get("locator", ""))]
    report.add("content.citations", not bad, f"{len(citations)} 条引用都带 PDF 页码" if not bad else f"{len(bad)} 条引用缺页码")


def check_previews(report: Report, samples: dict[str, Any], handoff: Path | None) -> None:
    rows = samples.get("records", [])
    report.facts["previews"] = {"version": samples.get("version", ""), "records": len(rows)}
    index: dict[str, Any] = {}
    if handoff is not None:
        index_path = handoff / "03_images" / "image_index.json"
        if index_path.exists():
            index = {f"ls_{int(item['source_id']):04d}": item for item in load_json(index_path)}

    missing: list[str] = []
    mismatched: list[str] = []
    for row in rows:
        sample_id = row.get("id", "")
        relative = str(row.get("imageUrl", "")).lstrip("/")
        path = SAMPLE_ROOT / relative
        if not path.exists():
            missing.append(f"{sample_id} 缺 {relative}")
            continue
        digest = sha256_of(path)
        if digest != row.get("sha256"):
            mismatched.append(f"{sample_id} 公开清单 sha256 不符")
            continue
        recorded = index.get(sample_id)
        if recorded and recorded.get("image_sha256") != digest:
            mismatched.append(f"{sample_id} 交接包 sha256 不符")
    report.add("previews.present", not missing, f"8 张公开预览都在 mobile/public/samples" if not missing else "；".join(missing))
    report.add(
        "previews.hash",
        not mismatched,
        f"{len(rows)} 张预览与公开清单" + ("及交接包" if index else "（交接包缺失，仅比对清单）") + "一致" if not mismatched else "；".join(mismatched),
    )


def write_markdown(report: Report, path: Path) -> None:
    facts = report.facts
    charts = facts.get("charts", {})
    content = facts.get("content", {})
    previews = facts.get("previews", {})
    lines = [
        "# 第 7 周图鉴与图表核对",
        "",
        "由 `scripts/check_week7_atlas.py` 生成；页面读数取自 2026-12-06 的 `#/statistics` 截图（430×932）。",
        "",
        "## 结论",
        "",
        f"- 检查项：{len(report.checks)} 条，失败 {len(report.problems)} 条。",
        f"- 内容版本：`{content.get('version', '')}`，{content.get('types', 0)} 类 / {content.get('cases', 0)} 例 / {content.get('comparisons', 0)} 组对比，"
        f"其中 {content.get('casesInPublicCatalog', 0)} 例有公开目录。",
        f"- 公开预览：{previews.get('records', 0)} 张，版本 `{previews.get('version', '')}`。",
        "",
        "## 图表重算 vs 页面读数",
        "",
        "| 图 | 脚本重算 | 页面显示 |",
        "| --- | --- | --- |",
        f"| 记录数 | {charts.get('records')} | {PAGE['records']} |",
        f"| 总面积 / 平均面积 | {charts.get('totalAreaKm2')} / {charts.get('meanAreaKm2')} km² | {PAGE['total_area_km2']} / {PAGE['mean_area_km2']} km² |",
        f"| 类型占比 | {charts.get('typeShares')} | {PAGE['type_shares']} |",
        f"| 纬度逐带计数 | {charts.get('latitudeBands')} | {PAGE['latitude_bands']} |",
        f"| 网格峰值格 | {charts.get('gridPeak')} | {PAGE['grid_peak']} |",
        f"| 面积累计（≤{PAGE['area_threshold_km2']} km²） | {charts.get('areaWithin')}/{charts.get('areaSample')} = {charts.get('areaSharePercent')}% | {PAGE['area_at_threshold']}/{PAGE['records']} = {PAGE['area_share_percent']}% |",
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
        "- 图表数据是公开样例 8 条，不是 2971 条完整编目；四类占比各 25% 是公开子集刻意取每类 2 条的结果，不代表编目分布。",
        "- 页面读数来自一次截图；交互（按类型筛选、滑块）后的数字不在本脚本覆盖范围。",
        "- 纬度带与网格的边界规则按页面实现重写（30° 一带、10° 一格），不是按地理习惯另立一套。",
        "",
    ]
    path.write_text("\n".join(lines), encoding="utf-8")


def run(*, out: Path | None, handoff: Path | None = None) -> Report:
    for required in (CATALOG, CONTENT, SAMPLES):
        if not required.exists():
            raise SystemExit(f"缺少输入文件：{required}")

    catalog = load_json(CATALOG)
    content = load_json(CONTENT)
    samples = load_json(SAMPLES)
    records = catalog.get("records", [])
    catalog_ids = {record.get("id", "") for record in records}

    report = Report()
    check_content(report, content, catalog_ids)
    check_charts(report, records)
    check_previews(report, samples, handoff)

    if out is not None:
        out.mkdir(parents=True, exist_ok=True)
        write_markdown(report, out / "atlas-check.md")
        payload = {
            "generatedAtUtc": __import__("datetime").datetime.now(__import__("datetime").timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "content": CONTENT.relative_to(REPO).as_posix(),
            "catalog": CATALOG.relative_to(REPO).as_posix(),
            "page": PAGE,
            "facts": report.facts,
            "checks": [{"name": c.name, "status": c.status, "detail": c.detail} for c in report.checks],
            "problems": len(report.problems),
        }
        (out / "atlas-check.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="第 7 周图鉴与图表核对")
    parser.add_argument("--out", type=Path, default=None, help="报告输出目录")
    parser.add_argument("--handoff", type=Path, default=DEFAULT_HANDOFF, help="交接包目录（比对预览哈希）")
    parser.add_argument("--skip-handoff", action="store_true", help="不比对交接包")
    args = parser.parse_args(argv)

    handoff = None if args.skip_handoff else args.handoff
    if handoff is not None and not handoff.exists():
        handoff = None

    report = run(out=args.out, handoff=handoff)
    for check in report.checks:
        print(f"{check.status:4} {check.name:28} {check.detail}")
    print("")
    if report.problems:
        print(f"核对未通过：{len(report.problems)} 条失败，共 {len(report.checks)} 条检查。")
        return 1
    print(f"核对通过：{len(report.checks)} 条检查全部通过。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
