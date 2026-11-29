"""Tests for the week-6 cross-client content version check."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

import check_content_version as checker
from export_atlas_content import DEFAULT_CONTENT, load_content


class ContentFactsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.content = load_content(DEFAULT_CONTENT)

    def test_counts_match_the_content(self) -> None:
        facts = checker.content_facts(self.content)
        self.assertEqual(facts["version"], self.content["version"])
        self.assertEqual(facts["types"], 4)
        self.assertEqual(facts["cases"], 12)
        self.assertEqual(facts["comparisons"], 2)
        self.assertEqual(facts["blocks"], 18)

    def test_digests_change_with_the_text(self) -> None:
        facts = checker.content_facts(self.content)
        changed = json.loads(json.dumps(self.content, ensure_ascii=False))
        changed["cases"][0]["observations"][0] = "改过的观察"
        other = checker.content_facts(changed)
        self.assertNotEqual(facts["textDigest"], other["textDigest"])
        self.assertEqual(facts["caseDigest"], other["caseDigest"])

    def test_version_mismatch_is_reported(self) -> None:
        ends = {
            "export": {"status": "ok", "version": "atlas-19990101-v0", "types": 4, "cases": 12, "comparisons": 2},
            "sqlite": {"status": "ok", "version": self.content["version"], "types": 4, "cases": 12},
        }
        problems = checker.compare(self.content, ends)
        self.assertEqual(len(problems), 1)
        self.assertIn("export", problems[0])

    def test_skipped_ends_do_not_fail_the_check(self) -> None:
        problems = checker.compare(
            self.content, {"api": {"status": "skip", "detail": "未提供 --ready-db"}}
        )
        self.assertEqual(problems, [])


class DocReferenceTest(unittest.TestCase):
    def test_only_lines_without_the_current_version_are_stale(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "a.md").write_text("当前版本 `atlas-20261115-v3`\n", encoding="utf-8")
            (root / "b.md").write_text("旧版 atlas-20261108-v1\n", encoding="utf-8")
            (root / "c.md").write_text(
                "版本号 `atlas-20261108-v1` → `atlas-20261115-v3`\n", encoding="utf-8"
            )
            refs = checker.doc_version_refs([root], "atlas-20261115-v3")
        stale = [ref for ref in refs if ref["stale"]]
        self.assertEqual(len(refs), 3)
        self.assertEqual(len(stale), 1)
        self.assertTrue(stale[0]["file"].endswith("b.md"))
        self.assertEqual(stale[0]["versions"], ["atlas-20261108-v1"])


class ExportAndRetrievalTest(unittest.TestCase):
    def test_export_and_agent_ends_agree_with_the_content(self) -> None:
        content = load_content(DEFAULT_CONTENT)
        with tempfile.TemporaryDirectory() as directory:
            work = Path(directory)
            exported = checker.export_facts(DEFAULT_CONTENT, work)
            facts = checker.retrieval_facts(Path(exported["retrievalPath"]))
        self.assertEqual(exported["version"], content["version"])
        self.assertEqual(exported["blocks"], 18)
        self.assertEqual(facts["version"], content["version"])
        self.assertEqual(facts["docs"], 18)
        self.assertEqual(facts["types"], 4)
        self.assertEqual(facts["cases"], 12)
        self.assertEqual(facts["comparisons"], 2)
        self.assertTrue(facts["hits"])
        self.assertEqual(checker.compare(content, {"export": exported, "agent": facts}), [])


class RunTest(unittest.TestCase):
    def test_run_without_databases_reports_skips(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            out = Path(directory) / "report"
            code, report = checker.run(
                DEFAULT_CONTENT, out, catalog_db=None, ready_db=None, skip_docs=True
            )
            self.assertEqual(code, 0)
            self.assertEqual(report["verdict"], "consistent")
            self.assertEqual(report["ends"]["sqlite"]["status"], "skip")
            self.assertEqual(report["ends"]["api"]["status"], "skip")
            self.assertTrue((out / "content-version.md").exists())
            self.assertTrue((out / "content-version.json").exists())
            markdown = (out / "content-version.md").read_text(encoding="utf-8")
            self.assertIn("跨端内容版本核对", markdown)


if __name__ == "__main__":
    unittest.main()
