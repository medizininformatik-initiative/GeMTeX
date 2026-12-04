"""Reusable Click option decorators."""

from __future__ import annotations

import pathlib

import click

from ..sanitization import (
    SUPPORTED_ASSOCIATION_TYPES,
    format_association_type_descriptions,
)
from ..snomed import DumpMode, FilterMode
from .types import ClickEnumChoice, ClickUnion


def click_server_options(fnc):
    fnc = click.option(
        "--use-secure_protocol", is_flag=True, help="Whether to use 'https'."
    )(fnc)
    fnc = click.option(
        "--port",
        default=8080,
        help="Port on which the Snowstorm/INCEpTION instance runs.",
    )(fnc)
    fnc = click.option(
        "--ip",
        default="localhost",
        help="The IP address of the Snowstorm/INCEpTION instance.",
    )(fnc)
    return fnc


def click_inception_client_options(fnc):
    fnc = click.option(
        "--inception-project",
        default=None,
        help="The name of the INCEpTION project (URL slug).",
    )(fnc)
    fnc = click.option(
        "--inception-password",
        default=None,
        help="The username for the INCEpTION client (needs to have REMOTE role).",
    )(fnc)
    fnc = click.option(
        "--inception-username",
        default=None,
        help="The username for the INCEpTION client (needs to have REMOTE role).",
    )(fnc)
    return fnc


def click_log_level(fnc):
    fnc = click.option(
        "--log-level",
        default="INFO",
        type=click.Choice(
            ["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"], case_sensitive=False
        ),
        help="The log level.",
    )(fnc)
    return fnc


def common_click_args(fnc):
    fnc = click.argument("root_code", default="138875005")(fnc)
    return fnc


def log_documents_options(fnc):
    """Apply options for the log-critical-documents command."""
    fnc = click.option(
        "--include-annotator", multiple=True,
        help="Process only these annotators (repeatable, case-insensitive). Skips prompts; exclusions take precedence. Unknown names warn and are ignored; no matching inclusions process nothing.",
    )(fnc)
    fnc = click.option(
        "--exclude-annotator", multiple=True,
        help="Exclude an annotator (repeatable, case-insensitive). Overrides inclusions and skips prompts. Unknown names warn and are ignored; excluding everyone is rejected.",
    )(fnc)
    fnc = click.option(
        "--no-ignore-overlap", is_flag=True,
        help="Disable ignore-overlap layers (including the default No_Human layer).",
    )(fnc)
    fnc = click.option(
        "--store-scope", default=None,
        help=("SQLite scope EXPORT_ID:VIEW_KIND: e.g. 1:annotation selects annotation views "
              "from export 1; '*:annotation' selects that kind across exports; '*:*' selects all views. "
              "Omit only when the store has one view kind (all exports of that kind are used). "
              "Combined scopes reject duplicate document/annotator identities. Not used for ZIP/API inputs."),
    )(fnc)
    fnc = click.option(
        "--id-feature",
        default="id",
        show_default=True,
        help="Name of the annotation string feature that stores the SNOMED CT ID/SCTID.",
    )(fnc)
    fnc = click.option(
        "--id-prefix",
        default="http://snomed.info/id/",
        show_default=True,
        help=(
            "Prefix used before the SCTID in the annotation ID feature. "
            "Use an empty string for plain SCTIDs."
        ),
    )(fnc)
    fnc = click.option(
        "--ignore-overlap-mode",
        default="overlap",
        show_default=True,
        type=click.Choice(["overlap", "covered-by", "contains", "exact"], case_sensitive=False),
        help="How target annotations must match ignore-overlap annotations to be ignored.",
    )(fnc)
    fnc = click.option(
        "--ignore-overlap-type",
        multiple=True,
        default=("webanno.custom.No_Human",),
        show_default=True,
        help="Annotation layer/type whose overlapping spans suppress faulty-code findings on target annotations. Can be provided multiple times.",
    )(fnc)
    fnc = click.option(
        "--annotation-type",
        multiple=True,
        default=("gemtex.Concept", "webanno.custom.Concept"),
        show_default=True,
        help="Target annotation layer/type to check for SNOMED CT codes. Can be provided multiple times.",
    )(fnc)
    fnc = click.option(
        "--forbid-prompt",
        is_flag=True,
        help="Disable interactive include/exclude annotator selection. Processes all annotators unless explicit inclusion/exclusion filters are supplied. Useful for non-interactive/Docker runs.",
    )(fnc)
    fnc = click.option(
        "--omit-dump",
        is_flag=True,
        help="Omits the creation of a dump of all concepts in the project and their respective offsets (if not omitted, it is saved alongside the log file).",
    )(fnc)
    fnc = click.option(
        "--keep-export",
        is_flag=True,
        help="Keeps the temporary exported INCEpTION project (when using client) after processing.",
    )(fnc)
    fnc = click_log_level(fnc)
    fnc = click_inception_client_options(fnc)
    fnc = click_server_options(fnc)
    fnc = click.option(
        "--lists-path",
        default=None,
        help="The path to the lists file in 'hdf5' format. (default: default lists are used)",
    )(fnc)
    fnc = click.argument("process_path", type=click.STRING)(fnc)
    return fnc


def create_concept_id_dump_options(fnc):
    """Apply options for the create-concepts-dump command."""
    fnc = click_log_level(fnc)
    fnc = click.option(
        "--memoize-ancestors",
        is_flag=True,
        help="Use memoization when computing the compact ancestor/distance HDF5 extension. Disabled by default.",
    )(fnc)
    fnc = click.option(
        "--force-overwrite-concepts",
        is_flag=True,
        help="If this flag is set, an existing /concepts HDF5 extension will be rebuilt. Independent from --force-overwrite.",
    )(fnc)
    fnc = click.option(
        "--force-overwrite",
        is_flag=True,
        help="If this flag is set, the selected inclusion/exclusion-list HDF5 group will be overwritten.",
    )(fnc)
    fnc = click.option(
        "--not-recursive",
        is_flag=True,
        help="If this flag is set, the codes will not be resolved recursively and only the first level children will be returned.",
    )(fnc)
    fnc = click.option(
        "--filter-mode",
        default=FilterMode.POSITIVE,
        type=ClickEnumChoice(FilterMode),
        help="'positive': only concepts with specified codes/tags will be returned; 'negative': vice versa concepts with specified codes/tags will not be returned",
    )(fnc)
    fnc = click.option(
        "--filter-list",
        "-fl",
        default=None,
        type=ClickUnion((click.STRING, "str"), (click.File, "file")),
        multiple=True,
        help="When \"dump-mode == 'semantic'\", either multiple arguments of codes (or semantic tags) or a file that contains a code (semantic tag) per line.",
    )(fnc)
    fnc = click.option(
        "--dump-mode",
        default=DumpMode.VERSION,
        type=ClickEnumChoice(DumpMode),
        help="Whether to create an inclusion-list ('version') or exclusion-list ('semantic') code dump.",
    )(fnc)
    fnc = click.option(
        "--branch",
        default=0,
        type=ClickUnion((click.INT, "int"), (click.STRING, "str")),
        help="The branch (i.e. Release Version) of SNOMED on the server. Defaults to the first one found.",
    )(fnc)
    fnc = click.option(
        "--ip",
        default=None,
        help="Snowstorm IP/host. Required together with --port when --zip is not used.",
    )(fnc)
    fnc = click.option(
        "--port",
        default=None,
        type=click.INT,
        help="Snowstorm port. Required together with --ip when --zip is not used.",
    )(fnc)
    fnc = click.option(
        "--use-secure_protocol", is_flag=True, help="Whether to use 'https' for Snowstorm mode."
    )(fnc)
    fnc = click.option(
        "--write-legacy-policy-groups",
        is_flag=True,
        help="In RF2 ZIP mode, additionally write legacy /whitelist or /blacklist groups for older code.",
    )(fnc)
    fnc = click.option(
        "--rf2-view",
        default="snapshot",
        show_default=True,
        type=click.Choice(["snapshot", "full"], case_sensitive=False),
        help="RF2 release view to ingest from the ZIP.",
    )(fnc)
    fnc = click.option(
        "--policy-date",
        default=None,
        help="Policy date as YYYYMMDD for RF2 ZIP mode. Snapshot mode requires this to equal the Snapshot release date; Full mode reconstructs state at or before this date.",
    )(fnc)
    fnc = click.option(
        "--include-ancestors",
        is_flag=True,
        help="In RF2 ZIP mode, compute compact ancestor arrays under /concepts. Historical associations are included by default.",
    )(fnc)
    fnc = click.option(
        "--language",
        default="en",
        show_default=True,
        help="RF2 description language used in ZIP mode, e.g. 'en'.",
    )(fnc)
    fnc = click.option(
        "--output",
        default=None,
        type=click.Path(dir_okay=False, path_type=pathlib.Path),
        help="Output HDF5 path for RF2 ZIP mode. Defaults to data/gemtex_snomedct_codes_<release-date>.hdf5 when the date can be inferred.",
    )(fnc)
    fnc = click.option(
        "--zip",
        "rf2_zip",
        default=None,
        type=click.Path(exists=True, dir_okay=False, path_type=pathlib.Path),
        help="Path to a SNOMED CT RF2 release ZIP. If provided, HDF5 is generated from the release ZIP instead of Snowstorm.",
    )(fnc)
    fnc = common_click_args(fnc)
    return fnc


def build_snogit_cache_options(fnc):
    """Apply options for the build-snogit-cache command."""
    fnc = click_log_level(fnc)
    fnc = click.option(
        "--snogit-member",
        multiple=True,
        help=(
            "SNOGIT ZIP .dat member to include. Can be provided multiple times. "
            "Defaults to the newest general SNOGIT_*.dat member for ZIP inputs. "
            "Not needed when --snogit-source points directly to a .dat file."
        ),
    )(fnc)
    fnc = click.option(
        "--output",
        required=True,
        type=click.Path(dir_okay=False, path_type=pathlib.Path),
        help="Output path for the processed SNOGIT cache HDF5.",
    )(fnc)
    fnc = click.option(
        "--snogit-source",
        "--snogit-zip",
        "snogit_zip",
        required=True,
        type=click.Path(exists=True, dir_okay=False, path_type=pathlib.Path),
        help="Path to a SNOGIT release ZIP or a single SNOGIT .dat file.",
    )(fnc)
    fnc = click.option(
        "--hdf5",
        "hdf5_path",
        required=True,
        type=click.Path(exists=True, dir_okay=False, path_type=pathlib.Path),
        help="Main SNOMED/policy HDF5 used for concept-index mapping and policy filtering.",
    )(fnc)
    return fnc


class SuggestionDefaultsCommand(click.Command):
    """Resolve defaults before parsing, including eager --help handling."""

    def parse_args(self, ctx, args):
        from dataclasses import asdict
        from ..defaults import suggestion_defaults
        try:
            settings = asdict(suggestion_defaults())
        except ValueError as error:
            raise click.ClickException(str(error)) from error
        mode = settings.pop("release_blacklist_mode")
        settings.pop("snogit_bm25")  # CLI SNOGIT always requires an explicit cache.
        settings["association_type"] = settings.pop("allowed_association_types")
        settings["bm25_excluded_fsn_postfix"] = settings.pop("bm25_excluded_fsn_postfixes")
        settings["activate_historical_ancestor_fallback"] = settings.pop("historical_ancestor_fallback")
        settings["blacklist_suggestions"] = settings.pop("blacklist_bm25_suggestions")
        settings["enforce_embedded_blacklist"] = mode in {"embedded", "embedded+custom"}
        for name in ("ancestor_max_distance", "ancestor_max_relative_distance"):
            if settings[name] is None:
                settings[name] = -1
        ctx.default_map = {**settings, **(ctx.default_map or {})}
        return super().parse_args(ctx, args)

    def invoke(self, ctx):
        from ..defaults import suggestion_defaults
        if (ctx.params.get("target_view") == "release"
                and suggestion_defaults().release_blacklist_mode in {"custom", "embedded+custom"}
                and ctx.params.get("custom_blacklist") is None):
            raise click.ClickException("Configured custom exclusions require --custom-blacklist PATH.")
        return super().invoke(ctx)


def suggest_sanitization_options(fnc):
    """Apply options for the suggest-sanitization command."""
    from ..pipelines.suggestion_generation import SuggestionSettings
    defaults = SuggestionSettings()
    fnc = click_log_level(fnc)
    fnc = click.option(
        "--concept-rules", type=click.Path(exists=True, dir_okay=False, path_type=pathlib.Path),
        help="Opt in to applying concept-rules JSON to original annotations; requires --source-project. Writes an additional .decisions.json for review; never edits CAS.",
    )(fnc)
    fnc = click.option(
        "--source-project", type=click.Path(exists=True, dir_okay=False, path_type=pathlib.Path),
        help="Original ZIP or SQLite source for concept rules. Scope, layers and ID settings are inherited from findings metadata.",
    )(fnc)
    fnc = click.option(
        "--bm25-excluded-fsn-postfix", multiple=True,
        default=defaults.bm25_excluded_fsn_postfixes, show_default=True,
        help="Trailing FSN postfix to omit from BM25 matching (repeatable; replaces defaults). Use an empty string to disable cleanup.",
    )(fnc)
    fnc = click.option(
        "--custom-blacklist",
        default=None,
        type=click.Path(exists=True, dir_okay=False, path_type=pathlib.Path),
        help=(
            "Optional custom exclusion-list rule file for --target-view release. Uses the same format as exclusion-list filters: "
            "numeric SCTID lines exclude descendants-or-self; non-numeric lines exclude by FSN semantic tag."
        ),
    )(fnc)
    fnc = click.option(
        "--enforce-embedded-blacklist/--no-enforce-embedded-blacklist",
        default=False,
        help=(
            "In --target-view release mode, exclude concepts listed in the selected HDF5 embedded exclusion list. "
            "By default, release mode ignores the embedded exclusion list and allows all active release concepts."
        ),
    )(fnc)
    fnc = click.option(
        "--target-view",
        default=defaults.target_view,
        show_default=True,
        type=click.Choice(["policy", "release"], case_sensitive=False),
        help=(
            "Candidate validity mode for sanitization suggestions. 'policy' requires active + inclusion list - exclusion list; "
            "'release' requires active release concepts and does not require inclusion-list membership."
        ),
    )(fnc)
    fnc = click.option(
        "--ancestor-max-relative-distance",
        default=defaults.ancestor_max_relative_distance,
        show_default=True,
        type=float,
        help=(
            "Maximum relative is-a distance for ancestor fallback suggestions "
            "(distance divided by source depth-to-root). Use a negative value to disable."
        ),
    )(fnc)
    fnc = click.option(
        "--ancestor-max-distance",
        default=defaults.ancestor_max_distance,
        show_default=True,
        type=int,
        help=(
            "Maximum absolute is-a distance for active/historical ancestor fallback "
            "suggestions. Use a negative value to disable."
        ),
    )(fnc)
    fnc = click.option(
        "--activate-historical-ancestor-fallback/--no-historical-ancestor-fallback",
        default=defaults.historical_ancestor_fallback, show_default=True,
        help=(
            "After historical associations fail for inclusion-list findings, try nearest active "
            "acceptable ancestors first from active ancestor arrays, then through "
            "stored inactive is-a fallback edges. Candidate validity follows --target-view."
        ),
    )(fnc)
    fnc = click.option(
        "--bm25-max-candidates",
        default=defaults.bm25_max_candidates,
        show_default=True,
        type=int,
        help="Soft maximum BM25 candidates per finding; retain cutoff ties together, subject to explicit safety caps.",
    )(fnc)
    fnc = click.option(
        "--bm25-min-lexical-score",
        default=defaults.bm25_min_lexical_score,
        show_default=True,
        type=float,
        help="Minimum query-token overlap ratio required for semantic BM25 fallback suggestions.",
    )(fnc)
    fnc = click.option(
        "--bm25-semantic-tag-boost-percent",
        default=defaults.bm25_semantic_tag_boost_percent,
        show_default=True,
        type=click.FloatRange(0.0, 100.0),
        help="Percentage score boost for matching FSN semantic tags; 0 disables it. FSN tags are excluded from word matching.",
    )(fnc)
    fnc = click.option(
        "--bm25-min-score",
        default=defaults.bm25_min_score,
        show_default=True,
        type=float,
        help="Minimum BM25 score required for semantic BM25 fallback suggestions.",
    )(fnc)
    fnc = click.option(
        "--use-snogit-cache",
        default=None,
        type=click.Path(exists=True, dir_okay=False, path_type=pathlib.Path),
        help=(
            "Use optional SNOGIT/interface terms from this processed SNOGIT cache HDF5 "
            "for semantic BM25 candidates. This single option enables SNOGIT evidence."
        ),
    )(fnc)
    fnc = click.option(
        "--blacklist-suggestions/--no-blacklist-suggestions",
        default=defaults.blacklist_bm25_suggestions, show_default=True,
        help="Allow suggestion-only BM25 replacement suggestions for exclusion-list findings. Requires --semantic-bm25-fallback.",
    )(fnc)
    fnc = click.option(
        "--semantic-bm25-fallback/--no-semantic-bm25-fallback",
        default=defaults.semantic_bm25_fallback, show_default=True,
        help="Use semantic BM25 for unresolved inclusion-list findings as fallback.",
    )(fnc)
    fnc = click.option(
        "--association-type",
        multiple=True,
        default=defaults.allowed_association_types,
        show_default=True,
        type=click.Choice(SUPPORTED_ASSOCIATION_TYPES, case_sensitive=False),
        help="Historical association type allowed for sanitization suggestions. Can be provided multiple times. Meanings: "
        + format_association_type_descriptions().replace("\n", " "),
    )(fnc)
    fnc = click.option(
        "--output",
        default=None,
        type=click.Path(dir_okay=False, path_type=pathlib.Path),
        help="Output basename (without format extension). Appends .md, .json and .masked.csv; defaults to sanitization_suggestions_DD-MM-YYYY_HH-MM beside the findings JSON. CSV masks document/annotator names, not clinical text.",
    )(fnc)
    fnc = click.option(
        "--critical-findings",
        required=True,
        type=click.Path(exists=True, dir_okay=False, path_type=pathlib.Path),
        help="Path to the CriticalFindings JSON produced by log-critical-documents.",
    )(fnc)
    fnc = click.option(
        "--lists-path",
        required=True,
        type=click.Path(exists=True, dir_okay=False, path_type=pathlib.Path),
        help="Path to the sanitization-ready HDF5 policy file.",
    )(fnc)
    return fnc
