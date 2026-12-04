"""Export provenance survives finding/suggestion serialization and masked CSVs."""
import csv
from dataclasses import replace
import io
from pathlib import Path
import unittest

from snomed_post_processing.findings_io.mapping import critical_finding_from_dict, critical_finding_to_dict
from snomed_post_processing.findings_io import read_critical_findings_json_with_metadata
from snomed_post_processing.sanitization.json_io import (
    read_sanitization_suggestions_json_with_metadata, write_sanitization_suggestions_json,
)
from snomed_post_processing.sanitization.models import SanitizationSuggestion, SanitizationStatus
from snomed_post_processing.sanitization_context import masked_suggestions_csv


class ExportProvenanceTest(unittest.TestCase):
    def setUp(self):
        path = Path(__file__).parent / "projects/synthetic-annotator-scope/critical-findings.json"
        self.finding = read_critical_findings_json_with_metadata(path)[0][0]

    def test_findings_optional_export_and_strict_validation(self):
        legacy = critical_finding_to_dict(self.finding)
        self.assertNotIn("export_id", legacy)
        self.assertIsNone(critical_finding_from_dict(legacy).export_id)
        current = replace(self.finding, export_id=41)
        self.assertEqual(critical_finding_from_dict(critical_finding_to_dict(current)), current)
        for invalid in (True, "41", 0, -1, 1.5):
            with self.subTest(value=invalid), self.assertRaises(ValueError):
                critical_finding_from_dict({**legacy, "export_id": invalid})

    def test_suggestions_preserve_export_and_csv_masks_it(self):
        suggestions = [SanitizationSuggestion(replace(self.finding, export_id=export), SanitizationStatus.NO_REPLACEMENT)
                       for export in (41, 99, 41, None)]
        output = io.StringIO()
        write_sanitization_suggestions_json(suggestions, output)
        restored, _ = read_sanitization_suggestions_json_with_metadata(io.StringIO(output.getvalue()))
        self.assertEqual([item.finding.export_id for item in restored], [41, 99, 41, None])
        rows = list(csv.DictReader(io.StringIO(masked_suggestions_csv(restored).decode("utf-8-sig"))))
        self.assertEqual([row["Export"] for row in rows], ["export-1", "export-2", "export-1", ""])
        self.assertTrue(all(row["Covered text"] == self.finding.covered_text for row in rows))
