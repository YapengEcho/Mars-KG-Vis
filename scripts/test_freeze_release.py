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


class LineEndingTest(unittest.TestCase):
    """文本按 LF 归一、二进制按原字节——这是跨平台不误报的关键。"""

    def setUp(self) -> None:
        import tempfile

        self.temporary = tempfile.TemporaryDirectory()
        self.work = Path(self.temporary.name)

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def test_text_hash_ignores_crlf(self) -> None:
        lf = self.work / "a.json"
        crlf = self.work / "b.json"
        lf.write_bytes("第一行\n第二行\n".encode("utf-8"))
        crlf.write_bytes("第一行\r\n第二行\r\n".encode("utf-8"))
        self.assertEqual(fr.sha256_of(lf), fr.sha256_of(crlf))

    def test_binary_hash_keeps_raw_bytes(self) -> None:
        raw = self.work / "a.png"
        converted = self.work / "b.png"
        payload = b"\x89PNG\r\n\x1a\n\x00\x00"
        raw.write_bytes(payload)
        converted.write_bytes(payload.replace(b"\r\n", b"\n"))
        self.assertNotEqual(fr.sha256_of(raw), fr.sha256_of(converted))

    def test_frozen_text_hash_matches_git_blob(self) -> None:
        """仓库里文本的 blob 是 LF；归一后的哈希应当与它逐字节一致。"""
        import hashlib
        import subprocess

        try:
            subprocess.run(["git", "rev-parse", "HEAD"], cwd=fr.REPO, capture_output=True, check=True)
        except (OSError, subprocess.CalledProcessError):
            self.skipTest("没有 git，跳过 blob 对照")

        for relative in fr.FROZEN_FILES.values():
            blob = subprocess.run(
                ["git", "cat-file", "-p", f"HEAD:{relative}"], cwd=fr.REPO, capture_output=True, check=True
            ).stdout
            normalized = blob.replace(b"\r\n", b"\n")
            self.assertEqual(fr.sha256_of(fr.REPO / relative), hashlib.sha256(normalized).hexdigest(), relative)

    def test_freeze_records_line_ending_kind(self) -> None:
        payload = fr.load_freeze()
        for item in payload["files"]:
            expected = "binary" if item["role"] == "sample-preview" else "lf"
            self.assertEqual(item["lineEnding"], expected, item["path"])
        for item in payload["exports"]:
            self.assertEqual(item["lineEnding"], "lf", item["name"])



if __name__ == "__main__":
    unittest.main()
