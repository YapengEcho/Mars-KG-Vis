"""`check_week8_retrieval.py` 的测试。

真实导出跑一遍是这条链路的底线；其余用例都是故意改坏一份索引，确认对应检查会亮红，
防止哪天索引结构变了、检查却静默通过。
"""

from __future__ import annotations

import copy
import json
import sys
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS))

import check_week8_retrieval as chk  # noqa: E402


class RetrievalCheckTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.content = chk.load_json(chk.CONTENT)
        cls.catalog = chk.load_json(chk.CATALOG)
        cls.samples = chk.load_json(chk.SAMPLES)
        cls.records = cls.catalog["records"]
        cls.retrieval = chk.build_retrieval(cls.content, cls.records, cls.samples)
        cls.catalog_ids = {row["id"] for row in cls.records}

    def report_for(self, retrieval: dict) -> chk.Report:
        report = chk.Report()
        docs = [dict(doc) for doc in retrieval["docs"]]
        chk.check_structure(report, retrieval, self.content)
        chk.check_types(report, docs, self.content)
        chk.check_cases(report, docs, self.content)
        chk.check_comparisons(report, docs, self.content)
        chk.check_boundaries(report, docs, self.catalog_ids)
        return report

    def test_real_export_passes_every_check(self) -> None:
        report = self.report_for(self.retrieval)
        self.assertEqual([c.detail for c in report.problems], [])

    def test_doc_counts_are_four_twelve_two(self) -> None:
        report = self.report_for(self.retrieval)
        self.assertEqual(report.facts["retrieval"]["counts"], {"type_intro": 4, "case": 12, "compare": 2})

    def test_missing_case_doc_fails(self) -> None:
        broken = copy.deepcopy(self.retrieval)
        broken["docs"] = [doc for doc in broken["docs"] if doc["doc_id"] != "case-ls-0493"]
        self.assertTrue(any("缺文档" in c.detail for c in self.report_for(broken).problems))

    def test_case_title_mismatch_fails(self) -> None:
        broken = copy.deepcopy(self.retrieval)
        for doc in broken["docs"]:
            if doc["doc_id"] == "case-ls-0505":
                doc["title"] = "旧标题"
        self.assertTrue(any("标题不一致" in c.detail for c in self.report_for(broken).problems))

    def test_case_slide_ids_mismatch_fails(self) -> None:
        broken = copy.deepcopy(self.retrieval)
        for doc in broken["docs"]:
            if doc["doc_id"] == "case-ls-0528":
                doc["slide_ids"] = ["ls_9999"]
        self.assertTrue(any("slide_ids" in c.detail for c in self.report_for(broken).problems))

    def test_lowercase_document_version_fails(self) -> None:
        broken = copy.deepcopy(self.retrieval)
        broken["content_version"] = "atlas-20260101-v1"
        self.assertTrue(any(c.name == "index.version" for c in self.report_for(broken).problems))

    def test_coordinate_numbers_in_text_are_flagged(self) -> None:
        broken = copy.deepcopy(self.retrieval)
        for doc in broken["docs"]:
            if doc["doc_id"] == "case-ls-0493":
                doc["text"] += "\n坐标：西经 82.12°、南纬 4.76°"
        self.assertTrue(any(c.name == "index.no_coordinates" for c in self.report_for(broken).problems))

    def test_prose_about_latitude_is_allowed(self) -> None:
        broken = copy.deepcopy(self.retrieval)
        for doc in broken["docs"]:
            if doc["doc_id"] == "case-ls-0688":
                doc["text"] += "\n纬度接近赤道，与其余 11 例不在同一纬度带。"
        self.assertFalse(any(c.name == "index.no_coordinates" for c in self.report_for(broken).problems))

    def test_public_scope_mismatch_fails(self) -> None:
        broken = copy.deepcopy(self.retrieval)
        for doc in broken["docs"]:
            if doc["doc_id"] == "case-ls-0591":
                doc["slide_ids"] = ["ls_0493"]
                doc["case_type"] = "SL"
        self.assertTrue(any(c.name == "index.public_scope" or "slide_ids" in c.detail for c in self.report_for(broken).problems))

    def test_missing_comparison_dimension_fails(self) -> None:
        broken = copy.deepcopy(self.retrieval)
        for doc in broken["docs"]:
            if doc["doc_id"] == "compare-sl-vs-sp":
                doc["text"] = "类型对比 滑移型与滑塌型\n只剩一行"
        self.assertTrue(any("缺维度" in c.detail for c in self.report_for(broken).problems))


if __name__ == "__main__":
    unittest.main()
