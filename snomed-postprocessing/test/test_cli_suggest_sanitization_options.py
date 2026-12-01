import pathlib
import unittest
from unittest.mock import patch

from click.testing import CliRunner

from snomed_post_processing.cli.app import suggest_sanitization_cli


class TestSuggestSanitizationCliOptions(unittest.TestCase):
    def test_cli_defaults_match_nicegui_generation_settings(self):
        from snomed_post_processing.pipelines.suggestion_generation import SuggestionSettings
        defaults = SuggestionSettings()
        params = {param.name: param.default for param in suggest_sanitization_cli.params}
        for cli, gui in (
            ("association_type", "allowed_association_types"),
            ("activate_historical_ancestor_fallback", "historical_ancestor_fallback"),
            ("blacklist_suggestions", "blacklist_bm25_suggestions"),
            ("bm25_excluded_fsn_postfix", "bm25_excluded_fsn_postfixes"),
            *((name, name) for name in ("target_view", "semantic_bm25_fallback", "ancestor_max_distance",
                "ancestor_max_relative_distance", "bm25_min_score", "bm25_min_lexical_score",
                "bm25_max_candidates", "bm25_semantic_tag_boost_percent")),
        ):
            with self.subTest(setting=cli):
                self.assertEqual(params[cli], getattr(defaults, gui))

    def test_cli_fallback_defaults_can_be_disabled(self):
        runner = CliRunner()
        with runner.isolated_filesystem():
            pathlib.Path("concepts.hdf5").touch()
            pathlib.Path("findings.json").write_text("{}", encoding="utf-8")
            with patch("snomed_post_processing.cli.app.run_sanitization_check") as pipeline:
                result = runner.invoke(suggest_sanitization_cli, [
                    "--lists-path", "concepts.hdf5", "--critical-findings", "findings.json",
                    "--no-historical-ancestor-fallback", "--no-semantic-bm25-fallback",
                    "--no-blacklist-suggestions", "--bm25-excluded-fsn-postfix", "",
                    "--association-type", "SAME_AS",
                ])
            self.assertEqual(result.exit_code, 0, result.output)
            settings = pipeline.call_args.kwargs
            self.assertFalse(settings["activate_historical_ancestor_fallback"])
            self.assertFalse(settings["semantic_bm25_fallback"])
            self.assertFalse(settings["blacklist_suggestions"])
            self.assertEqual(settings["association_type"], ("SAME_AS",))
            self.assertEqual(settings["bm25_excluded_fsn_postfixes"], ("",))

    def test_release_view_options_are_exposed(self):
        result = CliRunner().invoke(suggest_sanitization_cli, ["--help"])

        self.assertEqual(result.exit_code, 0)
        self.assertIn("--bm25-semantic-tag-boost-percent", result.output)
        self.assertIn("--target-view", result.output)
        self.assertIn("policy", result.output)
        self.assertIn("release", result.output)
        self.assertIn("--custom-blacklist", result.output)
        self.assertIn("--enforce-embedded-blacklist", result.output)
        self.assertNotIn("--release-exclude-blacklist", result.output)
        self.assertNotIn("--release-include-blacklist", result.output)

    def test_semantic_tag_boost_is_forwarded_with_ten_percent_default(self):
        runner = CliRunner()
        with runner.isolated_filesystem():
            pathlib.Path("concepts.hdf5").touch()
            pathlib.Path("findings.json").write_text("{}", encoding="utf-8")
            arguments = ["--lists-path", "concepts.hdf5", "--critical-findings", "findings.json", "--output", "report"]
            for extra, expected in (([], 10.0), (["--bm25-semantic-tag-boost-percent", "37"], 37.0)):
                with patch("snomed_post_processing.cli.app.run_sanitization_check") as pipeline:
                    result = runner.invoke(suggest_sanitization_cli, arguments + extra)
                    self.assertEqual(result.exit_code, 0, result.output)
                    self.assertEqual(pipeline.call_args.kwargs["bm25_semantic_tag_boost_percent"], expected)
            for invalid in ("-1", "101"):
                result = runner.invoke(suggest_sanitization_cli, arguments + ["--bm25-semantic-tag-boost-percent", invalid])
                self.assertNotEqual(result.exit_code, 0)


if __name__ == "__main__":
    unittest.main()
