"""Check that one content version reaches every client (week 6).

The atlas text lives in `mobile/src/content/atlas.json` and travels to four other
places: the export artifacts, the SQLite import, the HTTP API and the Agent
retrieval documents. This script reads each end, compares the version plus the
counts and a digest of the case list, scans the docs for stale version strings and
writes one report.

Usage::

    python scripts/check_content_version.py --catalog-db <staging.db> --out <dir>

Both database flags are read-only: the script copies the file and reads what it
already stores, so an old library is reported as old. Use
`scripts/import_atlas_sqlite.py --publish` to refresh a library first if that is
what you want to check. `--db` needs the content already imported; `--ready-db`
additionally serves `/api/atlas` (it must be a published catalog). Without them
the SQLite/API ends are reported as skipped rather than failed.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import sys
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Any

SCRIPTS = Path(__file__).resolve().parent
REPO = SCRIPTS.parent
DEFAULT_CONTENT = REPO / "mobile" / "src" / "content" / "atlas.json"
VERSION_PATTERN = re.compile(r"atlas-\d{8}-v\d+")
DOC_ROOTS = ("docs", "contracts")

if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

import export_atlas_content  # noqa: E402  (needs the path insert above)


def canonical(value: Any) -> str:
    return hashlib.sha256(
        json.dumps(value, ensure_ascii=False, sort_keys=True).encode("utf-8")
    ).hexdigest()


def content_facts(content: dict[str, Any]) -> dict[str, Any]:
    cases = content["cases"]
    comparisons = content.get("comparisons", [])
    citations = sum(len(entry["citations"]) for entry in content["types"])
    citations += sum(len(item.get("citations", [])) for item in comparisons)
    return {
        "version": content["version"],
        "types": len(content["types"]),
        "cases": len(cases),
        "comparisons": len(comparisons),
        "citations": citations + len(cases),
        "blocks": len(content["types"]) + len(cases) + len(comparisons),
        "caseDigest": canonical(
            [(case["id"], case["type"], case["title"], case["citationLocator"]) for case in cases]
        ),
        "textDigest": canonical([(case["id"], case["observations"]) for case in cases]),
    }


def export_facts(content_path: Path, work: Path) -> dict[str, Any]:
    out = work / "export"
    summary = export_atlas_content.export(content_path, out, None)
    blocks = [
        json.loads(line)
        for line in (out / "atlas-search.jsonl").read_text(encoding="utf-8").splitlines()
        if line
    ]
    retrieval = json.loads((out / "atlas-retrieval.json").read_text(encoding="utf-8"))
    return {
        "version": summary["version"],
        "types": summary["types"],
        "cases": summary["cases"],
        "comparisons": summary["comparisons"],
        "citations": summary["citations"],
        "blocks": summary["searchBlocks"],
        "blockDigest": canonical([(block["id"], block["text"]) for block in blocks]),
        "retrievalDocs": len(retrieval["docs"]),
        "retrievalVersion": retrieval["version"],
        "retrievalPath": str(out / "atlas-retrieval.json"),
    }


def sqlite_facts(database: Path) -> dict[str, Any]:
    """Read what the database already holds - never imports the current content.

    The earlier version imported the new text into a copy first, so an old library
    looked up to date. This opens the file with `mode=ro` and reports the stored
    rows; importing is covered by its own test
    (`test_import_into_database_reports_its_own_version`).
    """

    import sqlite3  # noqa: PLC0415 - only needed for this end

    uri = database.resolve().as_uri() + "?mode=ro"
    connection = sqlite3.connect(uri, uri=True)
    connection.row_factory = sqlite3.Row
    try:
        meta = {
            row["key"]: json.loads(row["value"])
            for row in connection.execute("SELECT * FROM metadata")
        }
        types = connection.execute("SELECT COUNT(*) FROM atlas_types").fetchone()[0]
        cases = connection.execute("SELECT COUNT(*) FROM cases").fetchone()[0]
        links = connection.execute("SELECT COUNT(*) FROM case_documents").fetchone()[0]
        has_content = bool(
            connection.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='atlas_content'"
            ).fetchone()
        )
        comparisons = (
            connection.execute(
                "SELECT COUNT(*) FROM atlas_content WHERE kind='comparison'"
            ).fetchone()[0]
            if has_content
            else 0
        )
        titles = [row[0] for row in connection.execute("SELECT title FROM cases ORDER BY id")]
    finally:
        connection.close()
    imported = meta.get("atlasImport") or {}
    return {
        "version": meta.get("atlasContentVersion"),
        "hasContent": has_content,
        "types": types,
        "cases": cases,
        "comparisons": comparisons,
        "citations": links,
        "receiptSha256": imported.get("sha256"),
        "importedUtc": imported.get("importedUtc"),
        "titleDigest": canonical(titles),
    }


def api_facts(database: Path, work: Path) -> dict[str, Any]:
    """Ask the running API what it serves from the database as it stands."""

    from fastapi.testclient import TestClient  # noqa: PLC0415 - optional dependency

    from api.main import create_app  # noqa: PLC0415

    copy = work / "content-check-ready.db"
    shutil.copy2(database, copy)
    app = create_app(database_path=copy)
    with TestClient(app) as client:  # the catalog and content paths load in lifespan
        payload = client.get("/api/atlas").json()
        types = payload.get("types") or []
        cases = client.get("/api/cases", params={"pageSize": 50}).json()
    items = cases.get("items") or []
    return {
        "version": payload.get("contentVersion"),
        "catalogVersion": payload.get("version"),
        "dataMode": payload.get("dataMode"),
        "types": len(types),
        "cases": len(items),
        "comparisons": len(payload.get("comparisons") or []),
        "limits": len(payload.get("limits") or []),
        "caseIds": sorted(item["id"] for item in items),
    }


def retrieval_facts(path: Path) -> dict[str, Any]:
    from api.agent.retrieval import KeywordRetriever, load_docs  # noqa: PLC0415

    payload = json.loads(path.read_text(encoding="utf-8"))
    docs = load_docs(path)
    kinds = sorted({doc.doc_type for doc in docs})
    hits = KeywordRetriever(docs).search("滑移型 堆积", doc_type="type_intro", limit=3)
    return {
        "version": payload.get("version"),
        "docs": len(docs),
        "types": sum(1 for doc in docs if doc.doc_type == "type_intro"),
        "cases": sum(1 for doc in docs if doc.doc_type == "case"),
        "comparisons": sum(1 for doc in docs if doc.doc_type == "compare"),
        "kinds": kinds,
        "docDigest": canonical(sorted((doc.doc_id, doc.text) for doc in docs)),
        "hits": [doc.doc_id for doc in hits],
    }


def doc_version_refs(roots: list[Path], current: str) -> list[dict[str, Any]]:
    refs: list[dict[str, Any]] = []
    for root in roots:
        if not root.exists():
            continue
        for path in sorted(root.rglob("*.md")):
            if path.name == "content-version.md":
                continue  # the report itself lists versions; scanning it would just echo
            text = path.read_text(encoding="utf-8", errors="replace")
            try:
                label = str(path.relative_to(REPO)).replace("\\", "/")
            except ValueError:
                label = path.as_posix()
            for number, line in enumerate(text.splitlines(), 1):
                versions = VERSION_PATTERN.findall(line)
                if not versions:
                    continue
                refs.append(
                    {
                        "file": label,
                        "line": number,
                        "versions": versions,
                        "stale": current not in versions,
                    }
                )
    return refs


def compare(content: dict[str, Any], ends: dict[str, dict[str, Any]]) -> list[str]:
    problems: list[str] = []
    expected = content_facts(content)
    for name, facts in ends.items():
        if facts.get("status") in {"skip", "fail"}:
            continue
        if facts.get("version") != expected["version"]:
            problems.append(f"{name}: 版本 {facts.get('version')!r} 与内容 {expected['version']!r} 不一致")
        for key in ("types", "cases", "comparisons"):
            if facts.get(key) is not None and facts[key] != expected[key]:
                problems.append(f"{name}: {key} {facts[key]} 与内容 {expected[key]} 不一致")
    return problems


def write_report(report: dict[str, Any], out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    (out / "content-version.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    lines = [
        "# 跨端内容版本核对",
        "",
        f"- 内容版本：`{report['version']}`",
        f"- 结论：{report['verdict']}",
        f"- 不一致项：{len(report['problems'])}",
        "",
        "| 端 | 版本 | 类型 | 案例 | 对比 | 状态 | 说明 |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for name, facts in report["ends"].items():
        lines.append(
            "| {name} | {version} | {types} | {cases} | {comparisons} | {status} | {detail} |".format(
                name=name,
                version=facts.get("version") or "—",
                types=facts.get("types", "—"),
                cases=facts.get("cases", "—"),
                comparisons=facts.get("comparisons", "—"),
                status=facts.get("status", "ok"),
                detail=facts.get("detail", ""),
            )
        )
    if report["problems"]:
        lines += ["", "## 不一致项", ""] + [f"- {item}" for item in report["problems"]]
    stale = [ref for ref in report["docs"] if ref["stale"]]
    lines += ["", "## 文档中的版本引用", ""]
    if not report["docs"]:
        lines.append("- 未在 docs/contracts 里找到版本号引用")
    for ref in report["docs"]:
        mark = "（过期）" if ref["stale"] else ""
        versions = "、".join(f"`{item}`" for item in ref["versions"])
        lines.append(f"- `{ref['file']}:{ref['line']}` → {versions}{mark}")
    if stale:
        lines += ["", f"过期引用 {len(stale)} 处，交付前要同步到 `{report['version']}`。"]
    (out / "content-version.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def run(
    content_path: Path,
    out: Path,
    *,
    catalog_db: Path | None,
    ready_db: Path | None,
    skip_docs: bool,
) -> tuple[int, dict[str, Any]]:
    content = export_atlas_content.load_content(content_path)
    problems = export_atlas_content.check_content(content)
    if problems:
        for problem in problems:
            print(f"问题：{problem}")
        return 1, {"version": content.get("version"), "verdict": "content_invalid", "problems": problems}

    ends: dict[str, dict[str, Any]] = {}
    work = Path(tempfile.mkdtemp(prefix="content-version-"))
    try:
        exported = export_facts(content_path, work)
        ends["export"] = {
            key: exported[key]
            for key in ("version", "types", "cases", "comparisons", "citations", "blocks")
        }
        ends["export"]["status"] = "ok"
        ends["export"]["detail"] = f"检索片段 {exported['blocks']} 条，Agent 文档 {exported['retrievalDocs']} 条"
        ends["export"]["blockDigest"] = exported["blockDigest"]

        if catalog_db is None:
            ends["sqlite"] = {"status": "skip", "detail": "未提供 --db（已导入内容的库）"}
        else:
            try:
                facts = sqlite_facts(catalog_db)
                facts["status"] = "ok"
                if not facts.get("hasContent"):
                    facts["detail"] = "库里还没有导入过图鉴内容"
                else:
                    imported = facts.get("importedUtc") or "未记录导入时间"
                    facts["detail"] = f"库内既有内容，导入于 {imported}"
                ends["sqlite"] = facts
            except Exception as error:  # noqa: BLE001 - report the failure, keep going
                ends["sqlite"] = {"status": "fail", "detail": f"{type(error).__name__}: {error}"}

        if ready_db is None:
            ends["api"] = {"status": "skip", "detail": "未提供 --ready-db（已发布目录库）"}
        else:
            try:
                facts = api_facts(ready_db, work)
                facts["status"] = "ok"
                facts["detail"] = f"dataMode={facts['dataMode']}，限制 {facts['limits']} 条"
                ends["api"] = facts
            except Exception as error:  # noqa: BLE001
                ends["api"] = {"status": "fail", "detail": f"{type(error).__name__}: {error}"}

        try:
            facts = retrieval_facts(Path(exported["retrievalPath"]))
            facts["status"] = "ok"
            facts["detail"] = f"{facts['docs']} 条，检索命中 {', '.join(facts['hits']) or '无'}"
            ends["agent"] = facts
        except Exception as error:  # noqa: BLE001
            ends["agent"] = {"status": "fail", "detail": f"{type(error).__name__}: {error}"}
    finally:
        shutil.rmtree(work, ignore_errors=True)

    docs = [] if skip_docs else doc_version_refs([REPO / name for name in DOC_ROOTS], content["version"])
    report = {
        "version": content["version"],
        "generatedAt": datetime.now().astimezone().isoformat(timespec="seconds"),
        "content": content_facts(content),
        "ends": ends,
        "problems": compare(content, ends),
        "docs": docs,
    }
    stale = [ref for ref in docs if ref["stale"]]
    if stale:
        report["problems"].append(f"docs: {len(stale)} 处版本引用不是 {content['version']}")
    failures = [name for name, facts in ends.items() if facts.get("status") == "fail"]
    report["verdict"] = "consistent" if not report["problems"] and not failures else "inconsistent"
    write_report(report, out)
    return (0 if report["verdict"] == "consistent" else 1), report


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description="核对图鉴内容版本在各端是否一致")
    parser.add_argument("--content", type=Path, default=DEFAULT_CONTENT)
    parser.add_argument("--out", type=Path, required=True, help="报告输出目录")
    parser.add_argument("--db", dest="catalog_db", type=Path, help="已导入图鉴内容的库（只读，不重新导入）")
    parser.add_argument("--ready-db", type=Path, help="API 使用的内容库（只读，不重新导入）")
    parser.add_argument("--skip-docs", action="store_true")
    args = parser.parse_args(argv)

    code, report = run(
        args.content,
        args.out,
        catalog_db=args.catalog_db,
        ready_db=args.ready_db,
        skip_docs=args.skip_docs,
    )
    if "ends" not in report:
        return code
    for name, facts in report["ends"].items():
        print(f"{name}: {facts.get('status')} {facts.get('version') or ''} {facts.get('detail', '')}".rstrip())
    for problem in report["problems"]:
        print(f"问题：{problem}")
    print(f"内容版本 {report['version']}：{'各端一致' if code == 0 else '存在不一致'}")
    return code


if __name__ == "__main__":
    raise SystemExit(main())
