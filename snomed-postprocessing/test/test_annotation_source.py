"""Synthetic SQLite/ZIP equivalence; never modifies a clinical database."""
from contextlib import closing
from dataclasses import replace
import hashlib
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from snomed_post_processing.annotation_source import (
    iter_annotation_store_batches, read_annotation_store, store_scopes, store_annotators,
)
from snomed_post_processing.gui.streamlit.report_generation import generate_report
from snomed_post_processing.pipelines.policy_check import check_policy, PolicySettings
from snomed_post_processing.pipelines.suggestion_generation import generate_suggestions, SuggestionSettings
from snomed_post_processing.review_context import ReviewContext
from snomed_post_processing.sanitization.concept_rules import DEFAULT_CONCEPT_RULES, preview_concept_rules
from snomed_post_processing.uima_processing import process_inception_zip

FIXTURE = Path(__file__).parent / "projects" / "synthetic-annotator-scope"
LAYERS = ("gemtex.Concept", "webanno.custom.Concept")


def make_store(path):
    corpus = process_inception_zip(FIXTURE / "project.zip", annotation_types=list(LAYERS))
    texts = ReviewContext.from_project_path(FIXTURE / "project.zip").document_texts
    with closing(sqlite3.connect(path)) as connection, connection:
        connection.executescript("""
            PRAGMA user_version=2;
            CREATE TABLE exports(id INTEGER PRIMARY KEY, filename TEXT);
            CREATE TABLE documents(id INTEGER PRIMARY KEY, document_name TEXT);
            CREATE TABLE document_texts(id INTEGER PRIMARY KEY, document_hash_id INTEGER, text TEXT);
            CREATE TABLE annotation_views(id INTEGER PRIMARY KEY, export_id INTEGER, document_id INTEGER,
                document_hash_id INTEGER, document_text_id INTEGER, view_kind TEXT, annotator TEXT);
            CREATE TABLE annotations(id INTEGER PRIMARY KEY, document_hash_id INTEGER, layer TEXT,
                begin_offset INTEGER, end_offset INTEGER, covered_text TEXT, sctid TEXT);
            CREATE TABLE annotation_occurrence_links(id INTEGER PRIMARY KEY, annotation_id INTEGER, view_id INTEGER);
            INSERT INTO exports VALUES(1,'synthetic.zip');
        """)
        documents, payloads = {}, {}
        for annotator, container in corpus.annotators.items():
            for document, annotations in container.documents.items():
                if document not in documents:
                    identity = len(documents) + 1
                    documents[document] = identity
                    connection.execute("INSERT INTO documents VALUES(?,?)", (identity, document))
                    connection.execute("INSERT INTO document_texts VALUES(?,?,?)", (identity, identity, texts[document]))
                identity = documents[document]
                view = connection.execute("INSERT INTO annotation_views(export_id,document_id,document_hash_id,document_text_id,view_kind,annotator) VALUES(1,?,?,?,'annotation',?)",
                                          (identity, identity, identity, annotator)).lastrowid
                for i in range(annotations.length):
                    code = annotations.snomed_codes[i].decode()
                    values = (identity, str(annotations.layers[i]), *map(int, annotations.offsets[i]),
                              str(annotations.text[i]), None if code == 'nan' else code)
                    if values not in payloads:
                        payloads[values] = connection.execute("INSERT INTO annotations(document_hash_id,layer,begin_offset,end_offset,covered_text,sctid) VALUES(?,?,?,?,?,?)", values).lastrowid
                    connection.execute("INSERT INTO annotation_occurrence_links(annotation_id,view_id) VALUES(?,?)", (payloads[values], view))
    return path


class AnnotationSourceTest(unittest.TestCase):
    def test_cli_sqlite_writes_findings_and_never_uses_zip_or_api(self):
        from click.testing import CliRunner
        from snomed_post_processing.cli.app import log_documents
        with tempfile.TemporaryDirectory() as directory:
            store = make_store(Path(directory) / "input.sqlite")
            before = store.read_bytes()
            with patch("snomed_post_processing.pipelines.document_logging.get_project_zip", side_effect=AssertionError), patch(
                "snomed_post_processing.pipelines.document_logging.process_inception_zip", side_effect=AssertionError
            ):
                result = CliRunner().invoke(log_documents, [
                    str(store), "--lists-path", str(FIXTURE / "policy.hdf5"),
                    "--store-scope", "1:annotation", "--forbid-prompt", "--omit-dump", "--no-ignore-overlap",
                ])
            self.assertEqual(result.exit_code, 0, str(result.exception) + result.output)
            reports = list(Path(directory).glob("critical_findings_*.json"))
            self.assertEqual(len(reports), 1)
            data = json.loads(reports[0].read_text(encoding="utf-8"))
            self.assertEqual(data["metadata"]["store_scope"], "1:annotation")
            self.assertEqual(data["metadata"]["annotation_source_file"], "input.sqlite")
            self.assertEqual(data["metadata"]["annotators"], ["alice", "bob"])
            self.assertTrue(data["findings"])
            self.assertEqual(store.read_bytes(), before)
            self.assertEqual(len(list(Path(directory).glob("*.md"))), 2)

    def test_cli_exclusions_filter_sqlite_and_zip_and_skip_prompt(self):
        from click.testing import CliRunner
        from snomed_post_processing.cli.app import log_documents
        from shutil import copyfile
        with tempfile.TemporaryDirectory() as directory:
            store = make_store(Path(directory) / "input.sqlite")
            project = Path(directory) / "input.zip"
            copyfile(FIXTURE / "project.zip", project)
            for source, scope in ((store, ["--store-scope", "1:annotation"]), (project, [])):
                for excluded, success in (([" BOB "], True), (["alice", "bob"], False), ([" BOB ", "unknown"], True)):
                    with self.subTest(source=source.suffix, excluded=excluded), patch(
                        "snomed_post_processing.pipelines.document_logging.prompt_for_names", side_effect=AssertionError
                    ):
                        args = [str(source), "--lists-path", str(FIXTURE / "policy.hdf5"), "--no-ignore-overlap", *scope]
                        for name in excluded:
                            args += ["--exclude-annotator", name]
                        result = CliRunner().invoke(log_documents, args)
                        self.assertEqual(result.exit_code, 0 if success else 1, result.output)
                        if success:
                            report = next(Path(directory).glob("critical_findings_*.json"))
                            data = json.loads(report.read_text(encoding="utf-8"))
                            self.assertEqual(data["metadata"]["annotators"], ["alice"])
                            self.assertTrue(data["findings"])
                            self.assertTrue(all(item["annotator"].lower() == "alice" for item in data["findings"]))
                        else:
                            self.assertIn("Error:", result.output)

    def test_cli_inclusions_unknown_filters_and_explicit_all_scope(self):
        from click.testing import CliRunner
        from snomed_post_processing.cli.app import log_documents
        from shutil import copyfile
        cases = (
            (["--include-annotator", " ALICE ", "--include-annotator", "missing"], ["alice"], True),
            (["--exclude-annotator", "missing"], ["alice", "bob"], True),
            (["--include-annotator", "alice", "--exclude-annotator", "alice"], ["bob"], False),
            (["--include-annotator", "missing"], [], True),
            (["--forbid-prompt"], ["alice", "bob"], False),
        )
        for sqlite in (False, True):
            for flags, expected, warning in cases:
                with self.subTest(sqlite=sqlite, flags=flags), tempfile.TemporaryDirectory() as directory:
                    source = Path(directory) / ("source.sqlite" if sqlite else "source.zip")
                    if sqlite:
                        make_store(source)
                    else:
                        copyfile(FIXTURE / "project.zip", source)
                    args = [str(source), "--lists-path", str(FIXTURE / "policy.hdf5"), "--no-ignore-overlap", *flags]
                    if sqlite:
                        args += ["--store-scope", "1:annotation"]
                    with patch("snomed_post_processing.pipelines.document_logging.prompt_for_names", side_effect=AssertionError), patch(
                        "snomed_post_processing.pipelines.document_logging.logging.warning"
                    ) as log:
                        result = CliRunner().invoke(log_documents, args)
                    self.assertEqual(result.exit_code, 0, (result.output, result.exception))
                    if warning:
                        self.assertTrue(any("Unknown" in call.args[0] for call in log.call_args_list))
                    reports = list(Path(directory).glob("critical_findings_*.json"))
                    if not expected:
                        self.assertEqual(reports, [])
                    else:
                        data = json.loads(reports[0].read_text(encoding="utf-8"))
                        self.assertEqual(data["metadata"]["annotators"], expected)
                        self.assertTrue(all(item["annotator"].lower() in expected for item in data["findings"]))

    def setUp(self):
        self.owner = tempfile.TemporaryDirectory()
        self.addCleanup(self.owner.cleanup)
        self.path = make_store(Path(self.owner.name) / "annotations.sqlite")

    def test_occurrences_policy_suggestions_rules_and_context_match_zip(self):
        before = hashlib.sha256(self.path.read_bytes()).hexdigest()
        policy = PolicySettings(annotation_types=LAYERS)
        sql_policy = replace(policy, store_scope="*:annotation")
        original = check_policy(FIXTURE / "project.zip", FIXTURE / "policy.hdf5", policy)
        with patch("snomed_post_processing.pipelines.policy_check.process_inception_zip",
                   side_effect=AssertionError("SQLite policy checks must use bounded store batches")):
            stored = check_policy(self.path, FIXTURE / "policy.hdf5", sql_policy)
        self.assertTrue(all(finding.export_id == 1 for finding in stored.findings))
        self.assertEqual(tuple(replace(finding, export_id=None) for finding in stored.findings), original.findings)
        self.assertEqual(stored.reports["policy-report.md"], original.reports["policy-report.md"])
        self.assertEqual(stored.reports["policy-report.json"], original.reports["policy-report.json"])
        self.assertEqual(len(stored.findings), 10)
        corpus = process_inception_zip(self.path, annotation_types=list(LAYERS))
        self.assertEqual(sum(a.length for c in corpus.annotators.values() for a in c.documents.values()), 14)
        self.assertTrue(all(not a.ignore_overlaps for c in corpus.annotators.values() for a in c.documents.values()))
        with closing(sqlite3.connect(self.path)) as connection:
            self.assertLess(connection.execute("SELECT count(*) FROM annotations").fetchone()[0], 14)
        store_context = ReviewContext.from_project_path(self.path)
        store_texts = store_context.document_texts
        self.assertTrue(all(store_context.document_text(finding.document, export_id=finding.export_id)
                            == store_texts[finding.document] for finding in stored.findings))
        self.assertTrue(all(store_context.label(finding) != "No full document context loaded."
                            for finding in stored.findings))
        from snomed_post_processing.gui.streamlit import sanitization_run_tab
        with patch.object(sanitization_run_tab.st, "session_state", {}):
            lookup = sanitization_run_tab._project_document_text_lookup(self.path, store_scope="*:annotation")
        bridged_context = ReviewContext.from_metadata({}, document_texts=lookup)
        self.assertTrue(all(bridged_context.label(finding) == store_context.label(finding)
                            for finding in stored.findings))
        zip_texts = ReviewContext.from_project_path(FIXTURE / "project.zip").document_texts
        self.assertTrue(all(zip_texts[name] == text for name, text in store_texts.items()))
        self.assertTrue(all(finding.document in store_texts for finding in stored.findings))
        options = SuggestionSettings(semantic_bm25_fallback=False, snogit_bm25=False)
        results = [generate_suggestions(FIXTURE / "policy.hdf5", result.findings, {"annotators": []}, settings,
                                       options, binding="test", project=source)
                   for source, result, settings in ((self.path, stored, sql_policy), (FIXTURE / "project.zip", original, policy))]
        self.assertEqual(tuple(replace(item, finding=replace(item.finding, export_id=None))
                               for item in results[0].suggestions), results[1].suggestions)
        self.assertEqual(json.loads(results[0].json)["metadata"]["store_scope"], "*:annotation")
        stored_rules = preview_concept_rules(self.path, FIXTURE / "policy.hdf5", DEFAULT_CONCEPT_RULES,
                                             annotation_types=LAYERS, store_scope="*:annotation")
        self.assertTrue(all(item["export_id"] == 1 for item in stored_rules))
        self.assertEqual([{key: value for key, value in item.items() if key != "export_id"} for item in stored_rules],
                         preview_concept_rules(FIXTURE / "project.zip", FIXTURE / "policy.hdf5", DEFAULT_CONCEPT_RULES, annotation_types=LAYERS))
        self.assertEqual(hashlib.sha256(self.path.read_bytes()).hexdigest(), before)
        self.assertFalse(Path(str(self.path) + "-wal").exists())
        self.assertFalse(Path(str(self.path) + "-shm").exists())

    def test_streaming_batches_and_file_reports_remain_complete(self):
        batches = list(iter_annotation_store_batches(
            self.path, store_scope="*:annotation", annotation_types=LAYERS, batch_size=1,
        ))
        self.assertTrue(batches)
        self.assertTrue(all(sum(len(c.documents) for c in batch.annotators.values()) == 1 for batch in batches))
        output_dir = Path(self.owner.name) / "reports"
        output_dir.mkdir()
        with patch("snomed_post_processing.gui.streamlit.report_generation.tempfile.mkdtemp", return_value=str(output_dir)):
            paths = generate_report(
                self.path, FIXTURE / "policy.hdf5", annotation_types=list(LAYERS), store_scope="*:annotation",
            )
        self.assertEqual(len(paths[-1]), 10)
        self.assertTrue(all(path.exists() for path in paths[:4]))
        streamed_order = [(annotator, document) for batch in batches
                          for annotator, container in batch.annotators.items() for document in container.documents]
        full = read_annotation_store(self.path, store_scope="*:annotation", annotation_types=LAYERS).corpus
        full_order = [(annotator, document) for annotator, container in full.annotators.items()
                      for document in container.documents]
        self.assertEqual(streamed_order, full_order)

    def test_scope_filters_and_duplicate_view_rejection(self):
        self.assertEqual(store_scopes(self.path), {"*:annotation": "All exports · annotation"})
        self.assertEqual({name.lower() for name in store_annotators(self.path)}, {"alice", "bob"})
        data = read_annotation_store(self.path, annotator_filter=[" ALICE "], annotation_types=LAYERS)
        self.assertEqual(sum(a.length for c in data.corpus.annotators.values() for a in c.documents.values()), 7)
        with closing(sqlite3.connect(self.path)) as connection, connection:
            connection.execute("INSERT INTO exports VALUES(2,'second.zip')")
            connection.execute("INSERT INTO annotation_views(export_id,document_id,document_hash_id,document_text_id,view_kind,annotator) SELECT 2,document_id,document_hash_id,document_text_id,view_kind,annotator FROM annotation_views LIMIT 1")
        self.assertTrue(read_annotation_store(self.path).corpus.annotators)
        self.assertTrue(read_annotation_store(self.path, store_scope="1:annotation").corpus.annotators)
        with closing(sqlite3.connect(self.path)) as connection, connection:
            connection.execute("UPDATE annotation_views SET view_kind='curation' WHERE export_id=2")
        with self.assertRaisesRegex(ValueError, "scope first"):
            read_annotation_store(self.path)
        self.assertIn("*:curation", store_scopes(self.path))
        with closing(sqlite3.connect(self.path)) as connection, connection:
            connection.execute("INSERT INTO annotation_views(export_id,document_id,document_hash_id,document_text_id,view_kind,annotator) SELECT export_id,document_id,document_hash_id,document_text_id,view_kind,annotator FROM annotation_views WHERE export_id=1 LIMIT 1")
        with self.assertRaisesRegex(ValueError, "Multiple views"):
            read_annotation_store(self.path, store_scope="1:annotation")

    def test_pending_wal_and_conflicting_text_are_rejected(self):
        pending = self.path.with_name("pending.sqlite")
        pending.write_bytes(self.path.read_bytes())
        Path(str(pending) + "-wal").write_bytes(b"pending")
        with self.assertRaisesRegex(ValueError, "checkpointed"):
            read_annotation_store(pending)
        self.assertFalse(Path(str(pending) + "-shm").exists())
        with closing(sqlite3.connect(self.path)) as connection, connection:
            connection.execute("INSERT INTO document_texts SELECT 1000,document_hash_id,'conflicting text' FROM annotation_views LIMIT 1")
            connection.execute("UPDATE annotation_views SET document_text_id=1000 WHERE id=(SELECT max(id) FROM annotation_views WHERE document_id=(SELECT document_id FROM annotation_views LIMIT 1))")
        with self.assertRaisesRegex(ValueError, "conflicting text"):
            read_annotation_store(self.path, annotation_types=LAYERS)

    def test_missing_full_text_keeps_annotations_available(self):
        with closing(sqlite3.connect(self.path)) as connection, connection:
            connection.execute("UPDATE annotation_views SET document_text_id=NULL")
        data = read_annotation_store(self.path, annotation_types=LAYERS)
        self.assertFalse(data.document_texts)
        self.assertEqual(sum(a.length for c in data.corpus.annotators.values() for a in c.documents.values()), 14)

    def test_ignore_layers_offsets_and_version_are_validated_without_migration(self):
        with self.assertRaisesRegex(ValueError, "ignore-overlap layer"):
            read_annotation_store(self.path, ignore_overlap_types=["missing.Ignore"])
        original = read_annotation_store(self.path, annotation_types=LAYERS)
        available = sorted({str(layer) for container in original.corpus.annotators.values()
                            for annotations in container.documents.values() for layer in annotations.layers})
        data = read_annotation_store(self.path, annotation_types=LAYERS, ignore_overlap_types=available, ignore_overlap_mode="exact")
        self.assertTrue(all(a.ignore_mask.all() for c in data.corpus.annotators.values() for a in c.documents.values()))
        with closing(sqlite3.connect(self.path)) as connection, connection:
            connection.execute("UPDATE annotations SET end_offset=-1 WHERE id=1")
        with self.assertRaisesRegex(ValueError, "offsets"):
            read_annotation_store(self.path)
        with closing(sqlite3.connect(self.path)) as connection, connection:
            connection.execute("PRAGMA user_version=1")
        before = self.path.read_bytes()
        with self.assertRaisesRegex(ValueError, "schema v2"):
            read_annotation_store(self.path)
        self.assertEqual(self.path.read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
