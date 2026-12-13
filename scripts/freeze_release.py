"""第 8 周：冻结案例、图鉴与引用。

冻结的意思是：从这一刻起，下面这些文件的内容用 SHA-256 钉住，版本号写死；之后任何人改动
`atlas.json`、公开样例、目录子集或导出产物，`--check` 都会报出来，而不是等到答辩演示时
才发现「页面写的和报告里的不是一份东西」。

用法：

    # 重新生成冻结清单（改动内容后才跑，产物要一起提交）
    python scripts/freeze_release.py --write

    # 校验当前工作区是否仍与冻结清单一致（CI/交付前跑）
    python scripts/freeze_release.py --check

    # 只看差异，不写文件、不改退出码
    python scripts/freeze_release.py --diff

退出码：0 一致；1 有漂移；2 冻结清单不存在。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

SCRIPTS = Path(__file__).resolve().parent
REPO = SCRIPTS.parent
FREEZE = REPO / "docs" / "week8" / "freeze.json"

CONTENT = REPO / "mobile" / "src" / "content" / "atlas.json"
CATALOG = REPO / "examples" / "catalog.real-subset.json"
SAMPLES = REPO / "examples" / "recognition.samples.json"
SAMPLE_DIR = REPO / "mobile" / "public" / "samples"

# 冻结的文件：角色 -> 仓库相对路径。
FROZEN_FILES = {
    "content": "mobile/src/content/atlas.json",
    "catalog": "examples/catalog.real-subset.json",
    "samples": "examples/recognition.samples.json",
    "paper-reference": "docs/week3/atlas.md",
}

EXPORT_NAMES = (
    "atlas-content.json",
    "atlas-cases.csv",
    "atlas-citations.csv",
    "atlas-search.jsonl",
    "atlas-retrieval.json",
    "atlas-limits.md",
    "atlas-export-summary.json",
)

PAPER = {
    "title": "火星全球滑坡编目及分类初探",
    "doi": "10.13203/j.whugis20250300",
    "url": "https://doi.org/10.13203/j.whugis20250300",
    "locatorRule": "引用写 PDF 物理页码（表 2 第 8—9 页、图 3 第 9 页、图 4 第 10 页、图 5 第 11 页、图 6 第 12 页、3.2.4 节第 12—13 页）",
    "licenseNote": "论文与图件版权归原作者与期刊，仓库只记引用位置，不再分发 PDF 或裁片。",
}

SOURCE_NOTES = {
    "catalog": "老师提供的火星滑坡编目（2971 条），含经纬度、面积、边界与四类标签；原始纬度约定按第 3 周结论保留、未做换算",
    "samples": "交接包 03_images/train224 中经公开审核的 8 张 224×224 预览，与 examples/recognition.samples.json 一一对应",
    "ctxTiles": "火星球近景影像来自 ArcGIS 在线服务 OnMars/CTX1（Murray Lab V01 瓦片），仓库不分发",
    "content": "第 3—4 周编写的图鉴文案与案例索引，正文不改编目数值，运行时按 landslideId 关联目录",
}


@dataclass
class Drift:
    kind: str
    name: str
    expected: str
    actual: str

    def line(self) -> str:
        return f"{self.kind}: {self.name} 期望 {self.expected}，实际 {self.actual}"


BINARY_SUFFIXES = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".pdf", ".db", ".sqlite", ".zip", ".jar", ".apk"}


def is_binary(path: Path) -> bool:
    return path.suffix.lower() in BINARY_SUFFIXES


def sha256_of(path: Path) -> str:
    """文本先归一成 LF 再算哈希，二进制按原始字节。

    仓库开了 `core.autocrlf=true`：Windows 检出是 CRLF，CI 的 Linux 检出是 LF（git blob 本身
    也是 LF）。直接按工作区字节算哈希，内容没改也会在两端报出不同结果。文本统一按 LF 归一，
    二进制（PNG 等）不碰，避免把换行归一误用到图像上。
    """
    if not is_binary(path):
        return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()

    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def git_commit() -> str:
    try:
        return subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=REPO, capture_output=True, text=True, check=True
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return ""


def version_block() -> dict[str, str]:
    content = json.loads(CONTENT.read_text(encoding="utf-8"))
    catalog = json.loads(CATALOG.read_text(encoding="utf-8"))
    samples = json.loads(SAMPLES.read_text(encoding="utf-8"))
    return {
        "content": content.get("version", ""),
        "catalog": catalog.get("version", ""),
        "samples": samples.get("version", ""),
    }


def sample_files() -> list[Path]:
    return sorted(SAMPLE_DIR.glob("*.png"))


def export_artifacts(work: Path) -> list[Path]:
    """在临时目录里跑一次导出，冻结实际产物而不是脚本本身。

    导出脚本要的目录是「记录列表」，而 `examples/catalog.real-subset.json` 外面还包了
    `records` 和版本信息，所以先在临时目录摊平成列表再传进去，避免产物里案例行是空的。
    """
    import export_atlas_content as exporter  # noqa: PLC0415

    records = json.loads(CATALOG.read_text(encoding="utf-8"))["records"]
    flat = work / "catalog.records.json"
    flat.write_text(json.dumps(records, ensure_ascii=False), encoding="utf-8")
    exporter.export(CONTENT, work / "export", flat, SAMPLES)
    return [work / "export" / name for name in EXPORT_NAMES]


def fingerprint() -> dict[str, Any]:
    content = json.loads(CONTENT.read_text(encoding="utf-8"))
    cases = content.get("cases", [])
    citations = sum(
        len(item.get("citations", []))
        for item in content.get("types", []) + content.get("comparisons", [])
    ) + len(cases)
    catalog_ids = {row.get("id") for row in json.loads(CATALOG.read_text(encoding="utf-8"))["records"]}

    files: list[dict[str, Any]] = []
    for role, relative in FROZEN_FILES.items():
        path = REPO / relative
        files.append(
            {
                "role": role,
                "path": relative,
                "sha256": sha256_of(path),
                "bytes": path.stat().st_size,
                "lineEnding": "binary" if is_binary(path) else "lf",
            }
        )
    for path in sample_files():
        files.append(
            {
                "role": "sample-preview",
                "path": path.relative_to(REPO).as_posix(),
                "sha256": sha256_of(path),
                "bytes": path.stat().st_size,
                "lineEnding": "binary",
            }
        )

    with tempfile.TemporaryDirectory() as temporary:
        work = Path(temporary)
        exports = [
            {
                "name": path.name,
                "sha256": sha256_of(path),
                "bytes": path.stat().st_size,
                "lineEnding": "lf",
            }
            for path in export_artifacts(work)
        ]

    return {
        "versions": version_block(),
        "files": files,
        "exports": exports,
        "cases": {
            "count": len(cases),
            "ids": [case.get("id") for case in cases],
            "withPublicRecord": sum(1 for case in cases if case.get("landslideId") in catalog_ids),
        },
        "citations": {"locators": citations, "documents": 1, "document": PAPER["doi"]},
        "sources": SOURCE_NOTES,
        "paper": PAPER,
    }


def build(commit: str | None = None) -> dict[str, Any]:
    payload = fingerprint()
    payload.update(
        {
            "freezeVersion": "week8-20261213",
            "generatedUtc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "commit": commit or git_commit(),
        }
    )
    return payload


def diff(old: dict[str, Any], new: dict[str, Any]) -> list[Drift]:
    drifts: list[Drift] = []

    for key in ("content", "catalog", "samples"):
        if old["versions"].get(key) != new["versions"].get(key):
            drifts.append(Drift("version", key, old["versions"].get(key, ""), new["versions"].get(key, "")))

    def compare(items_old: list[dict[str, Any]], items_new: list[dict[str, Any]], kind: str, key: str) -> None:
        index_old = {item[key]: item["sha256"] for item in items_old}
        index_new = {item[key]: item["sha256"] for item in items_new}
        for name in sorted(set(index_old) | set(index_new)):
            if name not in index_new:
                drifts.append(Drift(kind, name, index_old[name][:12], "（已删除）"))
            elif name not in index_old:
                drifts.append(Drift(kind, name, "（新增）", index_new[name][:12]))
            elif index_old[name] != index_new[name]:
                drifts.append(Drift(kind, name, index_old[name][:12], index_new[name][:12]))

    compare(old["files"], new["files"], "file", "path")
    compare(old["exports"], new["exports"], "export", "name")

    if old["cases"]["ids"] != new["cases"]["ids"]:
        drifts.append(
            Drift(
                "cases",
                "ids",
                f"{old['cases']['count']} 个",
                f"{new['cases']['count']} 个（{new['cases']['ids']}）",
            )
        )
    if old["cases"].get("withPublicRecord") != new["cases"].get("withPublicRecord"):
        drifts.append(
            Drift(
                "cases",
                "withPublicRecord",
                str(old["cases"].get("withPublicRecord")),
                str(new["cases"].get("withPublicRecord")),
            )
        )
    if old["citations"]["locators"] != new["citations"]["locators"]:
        drifts.append(
            Drift("citations", "locators", str(old["citations"]["locators"]), str(new["citations"]["locators"]))
        )
    return drifts


def load_freeze() -> dict[str, Any]:
    return json.loads(FREEZE.read_text(encoding="utf-8"))


def run_check() -> tuple[list[Drift], dict[str, Any] | None]:
    if not FREEZE.exists():
        return [Drift("freeze", str(FREEZE.relative_to(REPO)), "存在", "缺失")], None
    old = load_freeze()
    new = build(commit=old.get("commit"))
    return diff(old, new), new


def run_write() -> dict[str, Any]:
    payload = build()
    FREEZE.parent.mkdir(parents=True, exist_ok=True)
    FREEZE.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return payload


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="冻结案例、图鉴与引用")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--write", action="store_true", help="重新生成 docs/week8/freeze.json")
    group.add_argument("--check", action="store_true", help="校验当前工作区与冻结清单一致")
    group.add_argument("--diff", action="store_true", help="只打印差异")
    args = parser.parse_args(argv)

    if args.write:
        payload = run_write()
        print(f"已写入 {FREEZE.relative_to(REPO)}：{len(payload['files'])} 个文件、{len(payload['exports'])} 个导出、{payload['cases']['count']} 个案例。")
        return 0

    if not FREEZE.exists():
        print(f"冻结清单不存在：{FREEZE.relative_to(REPO)}（先跑 --write）")
        return 2

    drifts, _ = run_check()
    if not drifts:
        print("冻结未变：文件、导出、版本、案例与引用都与清单一致。")
        return 0

    for drift in drifts:
        print(drift.line())
    print(f"检测到 {len(drifts)} 处漂移。内容确实要变时，跑 --write 重建清单并一起提交；否则说明有文件被意外改动。")
    return 0 if args.diff else 1


if __name__ == "__main__":
    sys.exit(main())
