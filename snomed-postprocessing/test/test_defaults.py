import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from click.testing import CliRunner

from snomed_post_processing.defaults import _load, suggestion_defaults
from snomed_post_processing.pipelines.suggestion_generation import SuggestionSettings
from snomed_post_processing.cli.app import suggest_sanitization_cli


class DefaultsTests(TestCase):
    def test_missing_and_partial_and_cached(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "defaults.json"
            self.assertEqual(_load(path), SuggestionSettings())
            _load.cache_clear()
            path.write_text(json.dumps({"schema_version": 1, "suggestions": {
                "bm25_min_score": 2, "ancestor_max_distance": None,
                "bm25_excluded_fsn_postfixes": [],
            }}))
            settings = _load(path)
            self.assertEqual(settings.bm25_min_score, 2)
            self.assertIsNone(settings.ancestor_max_distance)
            self.assertEqual(settings.bm25_excluded_fsn_postfixes, ())
            path.write_text("invalid")
            self.assertEqual(_load(path), settings)

    def test_snogit_boolean_defaults(self):
        for enabled in (False, True):
            with self.subTest(enabled=enabled), TemporaryDirectory() as directory:
                path = Path(directory) / "defaults.json"
                path.write_text(json.dumps({"schema_version": 1, "gui": {"suggestions": {"snogit_bm25": enabled}}}))
                self.assertIs(_load(path).snogit_bm25, enabled)

    def test_supplied_configuration_lists_every_default(self):
        from dataclasses import asdict
        path = Path(__file__).resolve().parents[1] / "config/defaults.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        expected = asdict(SuggestionSettings())
        self.assertEqual(set(data["suggestions"]), set(expected) - {"snogit_bm25"})
        self.assertEqual(data["gui"], {"suggestions": {"snogit_bm25": True}})
        self.assertEqual(_load(path), SuggestionSettings())

    def test_invalid_gui_configuration(self):
        for gui in ([], {"unknown": True}, {"suggestions": []},
                    {"suggestions": {"bm25_min_score": 2}},
                    {"suggestions": {"snogit_bm25": "false"}}):
            with self.subTest(gui=gui), TemporaryDirectory() as directory:
                path = Path(directory) / "defaults.json"
                path.write_text(json.dumps({"schema_version": 1, "gui": gui}))
                with self.assertRaisesRegex(ValueError, "Invalid defaults file"):
                    _load(path)

    def test_invalid_configuration(self):
        for values in ({"typo": True}, {"bm25_min_score": True}, {"bm25_min_score": -1},
                       {"bm25_max_candidates": 2.5}, {"semantic_bm25_fallback": "false"},
                       {"allowed_association_types": ["INVALID"]},
                       {"bm25_excluded_fsn_postfixes": "action"}, {"snogit_bm25": True}):
            with self.subTest(values=values), TemporaryDirectory() as directory:
                path = Path(directory) / "defaults.json"
                path.write_text(json.dumps({"schema_version": 1, "suggestions": values}))
                with self.assertRaisesRegex(ValueError, "Invalid defaults file"):
                    _load(path)
        for content in ("invalid", "[]", '{"schema_version": true}', '{"schema_version": 2}'):
            with TemporaryDirectory() as directory:
                path = Path(directory) / "defaults.json"
                path.write_text(content)
                with self.assertRaises(ValueError):
                    _load(path)

    def test_cli_configuration_overrides_and_help(self):
        runner = CliRunner()
        with runner.isolated_filesystem():
            Path("config").mkdir()
            Path("config/defaults.json").write_text(json.dumps({"schema_version": 1, "suggestions": {
                "bm25_min_score": 2.75, "semantic_bm25_fallback": False,
                "blacklist_bm25_suggestions": False, "ancestor_max_distance": None,
                "allowed_association_types": ["SAME_AS"], "bm25_excluded_fsn_postfixes": [],
            }, "gui": {"suggestions": {"snogit_bm25": True}}}))
            self.assertEqual(suggestion_defaults().bm25_min_score, 2.75)
            result = runner.invoke(suggest_sanitization_cli, ["--help"])
            self.assertEqual(result.exit_code, 0, result.output)
            self.assertIn("2.75", result.output)
            Path("lists.hdf5").touch()
            Path("findings.json").touch()
            args = ["--lists-path", "lists.hdf5", "--critical-findings", "findings.json"]
            with patch("snomed_post_processing.cli.app.run_sanitization_check") as run:
                result = runner.invoke(suggest_sanitization_cli, args)
                self.assertEqual(result.exit_code, 0, (result.output, result.exception))
                self.assertEqual(run.call_args.kwargs["bm25_min_score"], 2.75)
                self.assertFalse(run.call_args.kwargs["semantic_bm25_fallback"])
                self.assertIsNone(run.call_args.kwargs["use_snogit_cache"])
                self.assertIsNone(run.call_args.kwargs["ancestor_max_distance"])
                result = runner.invoke(suggest_sanitization_cli, args + ["--bm25-min-score", "4", "--semantic-bm25-fallback"])
                self.assertEqual(result.exit_code, 0, (result.output, result.exception))
                self.assertEqual(run.call_args.kwargs["bm25_min_score"], 4)
                self.assertTrue(run.call_args.kwargs["semantic_bm25_fallback"])

    def test_streamlit_replacement_defaults_preserve_widget_choices(self):
        from streamlit.testing.v1 import AppTest
        app = AppTest.from_string('''
from pathlib import Path
from dataclasses import replace
from unittest.mock import patch
from snomed_post_processing.pipelines.suggestion_generation import SuggestionSettings
from snomed_post_processing.gui.streamlit.sidebar import _render_target_view_selector, _render_release_blacklist_selector
settings = replace(SuggestionSettings(), target_view="release", release_blacklist_mode="embedded")
with patch("snomed_post_processing.defaults.suggestion_defaults", return_value=settings):
    _render_target_view_selector()
    _render_release_blacklist_selector(Path("data"))
''').run()
        self.assertFalse(app.exception)
        self.assertEqual(app.session_state["target_view_selector"], "Active release")
        self.assertTrue(app.checkbox[0].value)
        # Exercise checkbox persistence separately: installed AppTest cannot serialize
        # segmented-control state during reruns.
        app = AppTest.from_string('''
from pathlib import Path
from dataclasses import replace
from unittest.mock import patch
from snomed_post_processing.pipelines.suggestion_generation import SuggestionSettings
from snomed_post_processing.gui.streamlit.sidebar import _render_release_blacklist_selector
with patch("snomed_post_processing.defaults.suggestion_defaults", return_value=replace(SuggestionSettings(), release_blacklist_mode="embedded")):
    _render_release_blacklist_selector(Path("data"))
''').run()
        app.checkbox[0].uncheck().run()
        self.assertFalse(app.exception)
        self.assertFalse(app.checkbox[0].value)

    def test_cli_invalid_defaults_are_actionable(self):
        runner = CliRunner()
        with runner.isolated_filesystem():
            Path("config").mkdir()
            Path("config/defaults.json").write_text("invalid")
            result = runner.invoke(suggest_sanitization_cli, ["--help"])
            self.assertNotEqual(result.exit_code, 0)
            self.assertIn("Invalid defaults file", result.output)
