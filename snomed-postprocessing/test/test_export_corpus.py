"""Exercise the multi-export corpus behind the retained public scope guard."""
from collections import Counter
from contextlib import closing
from dataclasses import replace
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from snomed_post_processing import annotation_source as source
from snomed_post_processing.pipelines.policy_check import PolicySettings, check_policy
from snomed_post_processing.review_context import ReviewContext
from snomed_post_processing.sanitization.concept_rules import DEFAULT_CONCEPT_RULES, preview_concept_rules
from test.test_annotation_source import make_store, FIXTURE, LAYERS


class ExportCorpusTest(unittest.TestCase):
    def test_overlapping_exports_keep_all_annotations_names_rules_and_texts(self):
        with TemporaryDirectory() as directory:
            path = make_store(Path(directory) / "multi.sqlite")
            with closing(sqlite3.connect(path)) as connection, connection:
                connection.execute("INSERT INTO exports VALUES(2, 'second.zip')")
                connection.execute("INSERT INTO document_texts SELECT id+100, document_hash_id+100, text || ' export two' FROM document_texts")
                connection.execute("INSERT INTO annotations SELECT id+100, document_hash_id+100, layer, begin_offset, end_offset, covered_text, sctid FROM annotations")
                connection.execute("INSERT INTO annotation_views SELECT id+100, 2, document_id, document_hash_id+100, document_text_id+100, view_kind, annotator FROM annotation_views")
                connection.execute("INSERT INTO annotation_occurrence_links SELECT id+100, annotation_id+100, view_id+100 FROM annotation_occurrence_links")
            before = path.read_bytes()
            settings = PolicySettings(annotation_types=LAYERS, store_scope="*:annotation")
            first = check_policy(path, FIXTURE / "policy.hdf5", replace(settings, store_scope="1:annotation"))
            second = check_policy(path, FIXTURE / "policy.hdf5", replace(settings, store_scope="2:annotation"))
            original_views = source._views

            def unchecked(connection, scope, annotators, **kwargs):
                return original_views(connection, scope, annotators, validate_identity=False)

            # Only bypass the public guard in this test, until document flags
            # and write-back validation have been integrated across both GUIs.
            with patch.object(source, "_views", side_effect=unchecked):
                stored = source.read_annotation_store(path, annotation_types=LAYERS)
                self.assertEqual(sum(a.length for c in stored.corpus.annotators.values()
                                     for a in c.documents.values()), 28)
                self.assertTrue(all(len(c.documents) == 6 for c in stored.corpus.annotators.values()))
                signature = lambda corpus: [(annotator, a.export_id, a.document_name, a.length)
                                            for annotator, container in corpus.annotators.items()
                                            for a in container.documents.values()]
                expected = signature(stored.corpus)
                for batch_size in (1, 16):
                    batches = source.iter_annotation_store_batches(path, annotation_types=LAYERS, batch_size=batch_size)
                    self.assertEqual([entry for batch in batches for entry in signature(batch)], expected)
                result = check_policy(path, FIXTURE / "policy.hdf5", settings)
                self.assertEqual(Counter(result.findings), Counter(first.findings + second.findings))
                self.assertEqual(len(result.findings), 20)
                self.assertTrue(all(not finding.document.startswith("[") for finding in result.findings))
                context = ReviewContext.from_project_path(path)
                self.assertEqual(context.document_texts, {})
                for finding in result.findings:
                    text1 = context.document_text(finding.document, export_id=1)
                    text2 = context.document_text(finding.document, export_id=2)
                    self.assertEqual(text2, text1 + " export two")
                    self.assertFalse(context.document_text(finding.document))
                rules = preview_concept_rules(path, FIXTURE / "policy.hdf5", DEFAULT_CONCEPT_RULES,
                                              annotation_types=LAYERS)
                self.assertEqual(Counter(item["export_id"] for item in rules), {1: 4, 2: 4})
            with self.assertRaisesRegex(source.AnnotationStoreError, "Multiple views"):
                source.read_annotation_store(path, annotation_types=LAYERS)
            self.assertEqual(path.read_bytes(), before)
