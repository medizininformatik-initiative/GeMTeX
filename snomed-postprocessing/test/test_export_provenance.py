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

    def test_rule_and_condition_keys_distinguish_exports(self):
        from snomed_post_processing.sanitization.concept_rules import decision_key
        from snomed_post_processing.sanitization.conditions import finding_key
        for export in (None, 1, 2):
            finding = replace(self.finding, export_id=export)
            decision = dict(document=finding.document, annotator=finding.annotator,
                            layer=finding.layer, offset=list(finding.offset), source_code=finding.code,
                            export_id=export)
            self.assertEqual(decision_key(decision), finding_key(finding))
        self.assertNotEqual(finding_key(replace(self.finding, export_id=1)),
                            finding_key(replace(self.finding, export_id=2)))

    def test_saved_contexts_are_export_specific(self):
        from snomed_post_processing.review_context import ReviewContext
        contexts = [dict(document=self.finding.document, annotator=self.finding.annotator,
                         code=self.finding.code, offset=list(self.finding.offset), export_id=export,
                         context=f"context for export {export}") for export in (1, 2)]
        context = ReviewContext.from_metadata({"finding_contexts": contexts})
        self.assertEqual(context.label(replace(self.finding, export_id=1)), "context for export 1")
        self.assertEqual(context.label(replace(self.finding, export_id=2)), "context for export 2")
        self.assertNotIn(context.label(self.finding), {"context for export 1", "context for export 2"})

    def test_review_decisions_retain_export_and_restore_only_matching_export(self):
        from snomed_post_processing.gui.nicegui.suggestions import load_suggestions_preview
        from snomed_post_processing.gui.nicegui.review import ReviewSession, load_review, ReviewError
        suggestions = [SanitizationSuggestion(replace(self.finding, export_id=export), SanitizationStatus.NO_REPLACEMENT)
                       for export in (1, 2)]
        output = io.StringIO()
        write_sanitization_suggestions_json(suggestions, output)
        state = load_suggestions_preview(output.getvalue().encode())
        session = ReviewSession(state)
        session.stage(state.findings[0].row_id, action="manual_edit")
        session.save()
        restored = load_review(session.export_text().encode(), state)
        self.assertEqual(restored.saved[0]["export_id"], 1)
        self.assertEqual(restored.saved[1]["export_id"], 2)
        self.assertTrue(restored.saved[0]["manual_edit"])
        self.assertFalse(restored.saved[1]["manual_edit"])
        import json
        payload = json.loads(session.export_text())
        payload["decisions"][0]["export_id"] = 999
        with self.assertRaises(ReviewError):
            load_review(json.dumps(payload).encode(), state)

    def test_document_review_flags_are_export_scoped_in_both_frontends(self):
        from snomed_post_processing._review_identity import document_key, source_document_filter
        from snomed_post_processing.gui.nicegui.suggestions import load_suggestions_preview
        from snomed_post_processing.gui.nicegui.review import ReviewSession, load_review
        from snomed_post_processing.gui.streamlit import sanitization_run_tab as tab
        from snomed_post_processing.review_context import ReviewContext
        from unittest.mock import patch
        suggestions = [SanitizationSuggestion(replace(self.finding, export_id=export), SanitizationStatus.NO_REPLACEMENT)
                       for export in (1, 2)]
        output = io.StringIO()
        write_sanitization_suggestions_json(suggestions, output)
        state = load_suggestions_preview(output.getvalue().encode())
        session = ReviewSession(state)
        session.mark_document(state.findings[0].row_id, True)
        session.save()
        key1, key2 = (document_key(item.finding) for item in suggestions)
        self.assertEqual(session.reviewed_documents, {key1})
        self.assertTrue(session.saved[0]["reviewed_by_human"])
        self.assertFalse(session.saved.get(1, {}).get("reviewed_by_human", False))
        restored = load_review(session.export_text().encode(), state)
        self.assertEqual(restored.reviewed_documents, {key1})
        self.assertEqual(source_document_filter({key1}, list(restored.saved.values())), {self.finding.document})
        with patch.object(tab.st, "session_state", {}):
            rows = tab._suggestions_to_review_rows(suggestions, ReviewContext())
            grouped = tab._group_rows_by_document(rows)
            self.assertEqual(set(grouped), {key1, key2})
            tab.st.session_state[tab._document_reviewed_key(key1)] = True
            decisions = tab._review_rows_to_decisions(rows, rows, {})
            self.assertEqual([item["export_id"] for item in decisions], [1, 2])
            self.assertTrue(all(item["document"] == self.finding.document for item in decisions))

    def test_automatic_document_flags_and_undo_do_not_cross_exports(self):
        from snomed_post_processing.gui.nicegui.suggestions import load_suggestions_preview
        from snomed_post_processing.gui.nicegui.review import ReviewSession
        from snomed_post_processing._review_identity import document_key
        from snomed_post_processing.sanitization.json_io import read_sanitization_suggestions_json_with_metadata
        source = read_sanitization_suggestions_json_with_metadata(
            Path(__file__).parent / "projects/synthetic-annotator-scope/suggestions.json")[0][1]
        suggestions = [replace(source, finding=replace(source.finding, export_id=export)) for export in (1, 2)]
        output = io.StringIO()
        write_sanitization_suggestions_json(suggestions, output)
        state = load_suggestions_preview(output.getvalue().encode())
        session = ReviewSession(state)
        key1, key2 = (document_key(item.finding) for item in suggestions)
        session.mark_document(state.findings[0].row_id, True)
        session.save()
        result = session.apply_automatic_conditions(("REPLACED_BY",))
        self.assertEqual(result.changed, 1)
        self.assertEqual(session.reviewed_documents, {key1, key2})
        self.assertFalse(session.saved[0]["apply"])
        self.assertTrue(session.saved[1]["apply"])
        session.undo_automatic_conditions()
        self.assertEqual(session.reviewed_documents, {key1})
        self.assertFalse(session.saved[0]["apply"])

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
