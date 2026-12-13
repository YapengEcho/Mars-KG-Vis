"""`scripts/check_week7_atlas.py` 的单元测试。

只测纯函数与两条集成路径，不依赖私有交接包：预览哈希用仓库里的公开样例，
交接包缺失时脚本会退化成只比对公开清单，这正是 `test_previews_skip_missing_handoff` 覆盖的情形。
"""

from __future__ import annotations

import copy
import json
import math
import sys
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent
REPO = SCRIPTS.parent
sys.path.insert(0, str(SCRIPTS))

import check_week7_atlas as checker  # noqa: E402


def record(longitude: float, latitude: float, area: float, kind: str = "SL") -> dict:
    return {"id": f"ls_{int(abs(longitude) * 100):04d}", "type": kind, "longitude": longitude, "latitude": latitude, "areaKm2": area}


class LatitudeBandTest(unittest.TestCase):
    def test_bands_start_at_the_south_pole(self):
        self.assertEqual(checker.latitude_band(-90), 0)
        self.assertEqual(checker.latitude_band(-60), 1)
        self.assertEqual(checker.latitude_band(-30), 2)
        self.assertEqual(checker.latitude_band(-0.001), 2)
        self.assertEqual(checker.latitude_band(0), 3)
        self.assertEqual(checker.latitude_band(30), 4)
        self.assertEqual(checker.latitude_band(90), 5)

    def test_out_of_range_values_are_clamped(self):
        self.assertEqual(checker.latitude_band(-120), 0)
        self.assertEqual(checker.latitude_band(120), 5)

    def test_counts_keep_the_page_order(self):
        rows = [record(-80, -4.7, 1), record(-79, -5.0, 1), record(10, 40, 1)]
        self.assertEqual(checker.latitude_counts(rows), [0, 0, 2, 0, 1, 0])


class GridPeakTest(unittest.TestCase):
    def test_returns_west_cell_when_two_cells_tie(self):
        rows = [record(-82.1, -4.7, 1), record(-83.7, -4.6, 1), record(-79.2, -4.8, 1), record(-79.1, -4.9, 1)]
        peak = checker.grid_peak(rows)
        self.assertEqual(peak["longitude"], "-90..-80")
        self.assertEqual(peak["latitude"], "-10..0")
        self.assertEqual(peak["count"], 2)
        self.assertEqual(peak["tiedCells"], 2)

    def test_empty_input(self):
        self.assertEqual(checker.grid_peak([])["count"], 0)


class AreaTest(unittest.TestCase):
    def test_cumulative_count_and_mean(self):
        rows = [record(1, 1, 1.0), record(2, 2, 4.0), record(3, 3, 20.54), record(4, 4, 100.0)]
        total, mean, within, sample = checker.area_stats(rows, 20.54)
        self.assertAlmostEqual(total, 125.54)
        self.assertAlmostEqual(mean, 31.385)
        self.assertEqual((within, sample), (3, 4))

    def test_ignores_missing_and_non_positive_areas(self):
        rows = [record(1, 1, 0), {"id": "ls_0001", "type": "SL", "longitude": 0, "latitude": 0, "areaKm2": None}]
        total, mean, within, sample = checker.area_stats(rows, 10)
        self.assertEqual((total, mean, within, sample), (0.0, 0.0, 0, 0))


class TypeShareTest(unittest.TestCase):
    def test_even_split(self):
        rows = [record(0, 0, 1, kind) for kind in ["SL", "SL", "SP", "SP", "FL", "FL", "CL", "CL"]]
        self.assertEqual(checker.type_shares(rows), {"SL": 25.0, "SP": 25.0, "FL": 25.0, "CL": 25.0})

    def test_rounds_half_up(self):
        rows = [record(0, 0, 1, "SL"), record(1, 1, 1, "SP"), record(2, 2, 1, "FL")]
        self.assertEqual(checker.type_shares(rows)["SL"], 33.3)


class ContentCheckTest(unittest.TestCase):
    def setUp(self):
        self.content = copy.deepcopy(json.loads(checker.CONTENT.read_text(encoding="utf-8")))
        catalog = json.loads(checker.CATALOG.read_text(encoding="utf-8"))
        self.catalog_ids = {item["id"] for item in catalog["records"]}

    def run_checks(self, content):
        report = checker.Report()
        checker.check_content(report, content, self.catalog_ids)
        return report

    def test_real_content_passes(self):
        report = self.run_checks(self.content)
        self.assertEqual([c.name for c in report.problems], [])

    def test_missing_number_in_title_is_reported(self):
        content = copy.deepcopy(self.content)
        content["cases"][0]["title"] = "远程堆积的滑移型"
        report = self.run_checks(content)
        self.assertIn("content.case_numbers", [c.name for c in report.problems])

    def test_case_registered_under_wrong_type_is_reported(self):
        content = copy.deepcopy(self.content)
        content["types"][0]["caseIds"].append(content["cases"][1]["id"])
        report = self.run_checks(content)
        self.assertIn("content.case_coverage", [c.name for c in report.problems])

    def test_citation_without_page_is_reported(self):
        content = copy.deepcopy(self.content)
        content["cases"][0]["citationLocator"] = "3.2.1 节"
        report = self.run_checks(content)
        self.assertIn("content.citations", [c.name for c in report.problems])


class RunTest(unittest.TestCase):
    def test_repository_inputs_pass_all_checks(self):
        report = checker.run(out=None, handoff=None)
        self.assertEqual([c.name for c in report.problems], [])
        self.assertEqual(report.facts["charts"]["records"], 8)
        self.assertEqual(report.facts["content"]["cases"], 12)

    def test_missing_preview_file_is_reported(self):
        samples = {"version": "test", "records": [{"id": "ls_0001", "imageUrl": "/samples/nope.png", "sha256": "0" * 64}]}
        report = checker.Report()
        checker.check_previews(report, samples, None)
        self.assertIn("previews.present", [c.name for c in report.problems])

    def test_tampered_preview_hash_is_reported(self):
        real = json.loads(checker.SAMPLES.read_text(encoding="utf-8"))
        samples = copy.deepcopy(real)
        samples["records"][0]["sha256"] = "0" * 64
        report = checker.Report()
        checker.check_previews(report, samples, None)
        self.assertIn("previews.hash", [c.name for c in report.problems])


if __name__ == "__main__":
    unittest.main()
