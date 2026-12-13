"""`freeze_release.py` 的测试。

重点是最后一条：**仓库里提交的 `docs/week8/freeze.json` 必须与工作区一致**。这样任何一次
改动图鉴文案、公开样例或导出脚本而忘了重新冻结，CI 都会当场失败，而不是等到答辩时才发现
报告里的哈希对不上。
"""

from __future__ import annotations

import copy
import json
import sys
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS))

import freeze_release as fr  # noqa: E402


class FreezeManifestTest(unittest.TestCase):
    def test_committed_freeze_matches_working_tree(self) -> None:
        drifts, payload = fr.run_check()
        self.assertIsNotNone(payload)
        self.assertEqual([drift.line() for drift in drifts], [])

    def test_freeze_covers_all_four_roles_and_eight_samples(self) -> None:
        payload = fr.load_freeze()
        roles = [item["role"] for item in payload["files"]]
        self.assertEqual(roles.count("content"), 1)
        self.assertEqual(roles.count("catalog"), 1)
        self.assertEqual(roles.count("samples"), 1)
        self.assertEqual(roles.count("sample-preview"), 8)
        self.assertEqual(len(payload["exports"]), 7)

    def test_versions_match_the_files(self) -> None:
        payload = fr.load_freeze()
        self.assertEqual(payload["versions"], fr.version_block())

    def test_case_ids_and_public_count_match_content(self) -> None:
        payload = fr.load_freeze()
        content = json.loads(fr.CONTENT.read_text(encoding="utf-8"))
        catalog = json.loads(fr.CATALOG.read_text(encoding="utf-8"))
        ids = [case["id"] for case in content["cases"]]
        self.assertEqual(payload["cases"]["ids"], ids)
        public = {row["id"] for row in catalog["records"]}
        self.assertEqual(payload["cases"]["withPublicRecord"], sum(1 for case in content["cases"] if case["landslideId"] in public))

    def test_citation_count_matches_content(self) -> None:
        payload = fr.load_freeze()
        content = json.loads(fr.CONTENT.read_text(encoding="utf-8"))
        expected = sum(len(item.get("citations", [])) for item in content["types"] + content["comparisons"]) + len(content["cases"])
        self.assertEqual(payload["citations"]["locators"], expected)


class DriftTest(unittest.TestCase):
    def setUp(self) -> None:
        self.base = fr.load_freeze()

    def test_same_input_has_no_drift(self) -> None:
        self.assertEqual(fr.diff(self.base, copy.deepcopy(self.base)), [])

    def test_file_hash_drift_is_reported(self) -> None:
        changed = copy.deepcopy(self.base)
        changed["files"][0]["sha256"] = "0" * 64
        drifts = fr.diff(self.base, changed)
        self.assertTrue(any(d.kind == "file" and d.name == self.base["files"][0]["path"] for d in drifts))

    def test_missing_file_is_reported(self) -> None:
        changed = copy.deepcopy(self.base)
        changed["files"] = changed["files"][1:]
        drifts = fr.diff(self.base, changed)
        self.assertTrue(any(d.actual == "（已删除）" for d in drifts))

    def test_export_hash_drift_is_reported(self) -> None:
        changed = copy.deepcopy(self.base)
        changed["exports"][2]["sha256"] = "f" * 64
        drifts = fr.diff(self.base, changed)
        self.assertTrue(any(d.kind == "export" for d in drifts))

    def test_version_drift_is_reported(self) -> None:
        changed = copy.deepcopy(self.base)
        changed["versions"]["content"] = "atlas-20261213-v4"
        drifts = fr.diff(self.base, changed)
        self.assertTrue(any(d.kind == "version" and d.name == "content" for d in drifts))

    def test_case_list_drift_is_reported(self) -> None:
        changed = copy.deepcopy(self.base)
        changed["cases"]["ids"] = changed["cases"]["ids"][:-1]
        changed["cases"]["count"] = len(changed["cases"]["ids"])
        drifts = fr.diff(self.base, changed)
        self.assertTrue(any(d.kind == "cases" for d in drifts))

    def test_public_count_drift_is_reported(self) -> None:
        changed = copy.deepcopy(self.base)
        changed["cases"]["withPublicRecord"] = 7
        drifts = fr.diff(self.base, changed)
        self.assertTrue(any(d.name == "withPublicRecord" for d in drifts))


if __name__ == "__main__":
    unittest.main()
