---
type: CLI Surface
title: Command-line interface
description: Public console scripts, command intent, and important safety/default semantics.
resource: /src/snomed_post_processing/cli/app.py
tags: [cli, click, workflows]
status: stable
generated: { by: pi-coding-agent/gpt-5, at: 2026-08-28T15:03:31Z }
sources:
  - id: pyproject
    resource: /pyproject.toml
    title: Console script declarations
  - id: cli-app
    resource: /src/snomed_post_processing/cli/app.py
    title: Click command implementations
  - id: docs
    resource: /snomed-post-processing/source-docs/index.md
    title: Migrated original project docs
---

# Console scripts

`pyproject.toml` exposes these commands:

| Command | Function | Use |
|---|---|---|
| `log-critical-documents` | `cli.app:log_documents` | Check annotations and write critical reports/artifacts. |
| `create-concepts-dump` | `cli.app:create_concept_id_dump` | Create SNOMED HDF5 from RF2 ZIP or Snowstorm. |
| `summarize-hdf5` | `cli.app:summarize_hdf5` | Print HDF5 metadata summary. |
| `build-snogit-cache` | `cli.app:build_snogit_cache_cli` | Create processed SNOGIT cache for BM25 evidence from a SNOGIT ZIP or single `.dat` file. |
| `suggest-sanitization` | `cli.app:suggest_sanitization_cli` | Generate Markdown/JSON suggestions and an identity-masked overview CSV. |
| `restore-annotation-store-cas` | `cli.app:restore_annotation_store_cas_cli` | Restore preserved CAS/type systems from one SQLite export into a new workspace ZIP. |
| `build-annotation-store` | `cli.app:build_annotation_store_cli` | Build a merged SQLite store of SNOMED annotation occurrences from INCEpTION export ZIPs. |
| `check-annotation-store-document` | `cli.app:check_annotation_store_document_cli` | Check whether an external plain-text document content hash exists in an annotation store. |
| `build-inception-shell-project` | `cli.app:build_inception_shell_project_cli` | Lower-level shell ZIP builder. |
| `build-inception-upload-artifacts` | `cli.app:build_inception_upload_artifacts_cli` | Lower-level repaired flattened CAS artifact builder. |
| `apply-decisions-to-inception` | `cli.app:apply_decisions_to_inception_cli` | Preferred one-step reviewed-decisions-to-INCEpTION workflow. |
| `deploy-inception-sanitized-project` | `cli.app:deploy_inception_sanitized_project_cli` | Lower-level deployment planner/applier. |
| `list-branches` | `cli.app:list_branches` | List Snowstorm branches. |
| `program-entry` | `cli.app:help_me` | Compatibility/help entry. |

# Common public workflows

## Check annotated documents

`log-critical-documents` checks configured annotation layers and normalizes a configured annotation ID feature to a plain SCTID. Use `--id-feature` for workflows that use a feature other than `id`; use `--id-prefix` to match workflows that store IDs with a different URI/string prefix. The default prefix is `http://snomed.info/id/`, and an empty value supports plain SCTIDs. See [Annotation layer requirements](/snomed-post-processing/data/annotation-layer-requirements.md).

### Interactive annotator selection

`inception/io.py:prompt_for_names` uses the existing Click dependency (PyInquirer removed). Zero/one annotator returns `None` without prompting; otherwise **Include all?** defaults to no. Yes returns `None` (all); no asks for `include` (default) or `exclude`, case-insensitively, then displays sorted original annotator names numbered from 1. Inclusion returns the selected names; exclusion returns the remaining original names using normalized case/whitespace matching. Excluding everyone retries instead of returning the all-annotators sentinel. Enter comma-separated numbers such as `1,3`; whitespace is accepted and duplicate numbers are deduplicated in input order. Selected original names are returned unchanged, with lowercase filtering still performed by the existing pipeline. Empty, malformed or out-of-range selections retry instead of falling back to all. EOF/Ctrl+C raises `click.Abort` and stops before processing. `--forbid-prompt` bypasses interactive selection; without explicit filters it processes all annotators. Repeatable `--include-annotator NAME` and `--exclude-annotator NAME` work for ZIP/API and SQLite inputs, normalize whitespace/case and skip prompts. Any supplied exclusion list takes precedence over inclusion, even when its names are unknown. Unknown names in either option log warnings and are ignored; all-unknown inclusion exits successfully without processing or writing reports (an empty backend filter must never accidentally select everyone). Unknown-only exclusion selects all available annotators. Excluding every available annotator remains an error. Findings metadata explicitly records every effective processed annotator, including all-annotator runs, rather than an empty-list sentinel; downstream suggestions inherit this concrete scope. This changes only the logging CLI, not other commands' unknown-name validation or legacy JSON interpretation. Docker supports both flags.

The PyInquirer dependency and orphaned prompt-toolkit/regex/wcwidth packages are removed from `uv.lock`; Pygments remains needed by pytest. Other retained package versions remain unchanged. Removing PyInquirer cleared its confirmed Python 3.11 import blocker. Before runtime configuration migration, 50 focused Python 3.9 regression tests and 10 prompt tests under the installed Python 3.11 interpreter passed; the latter reuse pure-Python sources only, not a fully migrated environment.

The project now targets Python 3.11.x (`requires-python = "~=3.11.0"`, `.python-version` = `3.11`, Docker base `python3.11-bookworm-slim`). The initial 62-package migration lock preserved retained versions. NiceGUI is now the standard frontend dependency; Streamlit is available through the optional `streamlit` extra. The shared `.venv-py311` can install the default workspace with `uv sync --locked`, or both frontends with `uv sync --locked --extra streamlit`. Python-3.9-only dependencies exceptiongroup/tomli/zipp were pruned by resolution. Dependency consistency, core/native imports and all 11 CLI help entry points pass. After optional NiceGUI integration and launcher tests, the full suite reports 280 passed, 3 existing GUI-default failures and 2 warnings; the same three failures were reproduced in the retained Python 3.9 environment. See the current validation backlog in `operations/follow-ups.md`. The existing 3.9 `.venv` is untouched. Use `UV_PROJECT_ENVIRONMENT=.venv-py311` to avoid replacing it through automatic uv sync, and use `--extra streamlit` on uv run/sync commands when the fallback frontend is needed. No live INCEpTION calls or Docker build were performed.

## Build HDF5 from RF2

```bash
uv run create-concepts-dump \
  --zip SnomedCT_Release_INT.zip \
  --output concepts.hdf5 \
  --policy-date YYYYMMDD \
  --include-ancestors \
  --dump-mode version \
  ROOT_CODE
```

Use `--filter-list` in version mode to add an embedded blacklist. Use `--dump-mode semantic` to create/update a blacklist policy view.

## Preserve/restore complete CAS in SQLite

`build-annotation-store --store-cas` is an opt-in for new stores (also required for later append). It implies full document text and preserves complete JSONCAS/XMI payloads, SHA-256-referenced external type systems and optional project configuration. Existing stores are not upgraded. Different type-system XML is retained separately; identical bytes share one compressed blob globally.

`restore-annotation-store-cas --store STORE.sqlite --store-scope 1:annotation --output restored.zip` restores a new JSON/XMI workspace, with optional repeatable `--annotator`, repeatable `--exclude-annotator`, and explicit `--project-template compatible-project.zip` when project configuration was absent. A non-empty exclusion list takes precedence over inclusion; excluding every available annotator is rejected. It never overwrites an existing output or modifies the DB, and is not a native `.ser`-based full-project backup. Use the workspace with shell/artifact deployment.

`apply-decisions-to-inception` also accepts a CAS-enabled SQLite `--source-project`, plus `--store-scope` (otherwise saved review scope), optional `--annotator` / `--exclude-annotator` filtering with exclusion precedence, and optional `--project-template`. It temporarily restores CAS, restores original CAS ID settings, and reuses existing repair/deployment gates. Scopes must match reviewed metadata; remote writes still require `--apply`. See [preservation workflow](../workflows/annotation-store.md#optional-complete-cas-preservation-and-restoration).

## Check a SQLite annotation store

`log-critical-documents` accepts a read-only schema-v2 SQLite store as its positional input, using bounded document batches rather than loading the full store. No CAS preservation is needed for analysis. Select an export/view with `--store-scope`; scope validation follows the shared SQLite reader.

```bash
uv run log-critical-documents annotations.sqlite \
  --store-scope 1:annotation \
  --lists-path concepts.hdf5 \
  --forbid-prompt --no-ignore-overlap
```

### Understanding `--store-scope`

A store can contain several imported project exports and several CAS view kinds. The scope syntax is `EXPORT_ID:VIEW_KIND`:

| Scope | Selects |
|---|---|
| `1:annotation` | Annotation views belonging to export ID 1. `1` is the store's internal export ID, not a document or annotator ID. |
| `*:annotation` | Annotation views across every export. |
| `*:*` | Every export and every stored view kind. |

Use the exact stored view kind; `annotation` is an example, not a universal value. Quote wildcard scopes in shells, e.g. `--store-scope '*:annotation'`. If omitted, a store with exactly one view kind uses all exports of that kind; multiple kinds require an explicit choice. Combined scopes preserve document/annotator identities separately by export ID, even when names and annotations coincide. Findings/suggestions retain original document names and per-row `export_id`; masked CSVs alias the Export column. Duplicates within one export/document/normalized-annotator identity remain rejected (select one view kind). CAS restoration/write-back still requires one matching export; legacy decisions are never automatically assigned an export.

To discover IDs and view kinds, inspect the SQLite file read-only (for example with DB Browser for SQLite), or use an installed SQLite CLI:

```bash
sqlite3 -readonly annotations.sqlite "SELECT DISTINCT e.id AS export_id, e.filename, v.view_kind FROM exports e JOIN annotation_views v ON v.export_id = e.id ORDER BY e.id, v.view_kind;"
```

The NiceGUI **Inspect SQLite scopes** control also shows available export/view choices. See [scope and provenance](../data/annotation-store-input.md#scope-and-provenance).

This produces the usual findings JSON and plain/masked Markdown reports alongside the input. Feed the `critical_findings_*.json` into `suggest-sanitization` below to obtain suggestions JSON, Markdown and masked CSV. The input database remains unchanged. Without `--forbid-prompt`, `--include-annotator` or `--exclude-annotator`, the interactive include/exclude annotator selection is available. Use repeatable `--exclude-annotator NAME` to process everyone else without prompting. `--no-ignore-overlap` explicitly disables the default `webanno.custom.No_Human` ignore layer; omit it when that layer is stored and should suppress findings. Requested unavailable ignore layers are rejected rather than silently ignored. ZIP/API behavior and defaults are unchanged.

## Generate suggestions

```bash
uv run suggest-sanitization \
  --lists-path concepts.hdf5 \
  --critical-findings critical_findings.json
```

The command defaults to the basename `sanitization_suggestions_DD-MM-YYYY_HH-MM` beside the findings JSON, using local run time like the policy reports, and writes `.md`, `.json`, and `.masked.csv` files. The optional `.decisions.json` shares that timestamp. Optional `--output PATH` specifies a fixed basename without an automatic timestamp, not a Markdown filename: `--output reports/review` writes `reports/review.md`, `reports/review.json`, and `reports/review.masked.csv`. Extensions are always appended (including for dotted basenames); the former Markdown-path interpretation is not retained. JSON uses the existing suggestions schema and is GUI-importable, preserving complete selectable/diagnostic candidates, BM25 precision, retrieval limits, source scope/context/ID metadata and effective generation settings. It is not masked. The CSV reuses the Streamlit overview schema and shared masking helper: only Document/Annotator are replaced by export-local numbered aliases; clinical/free text is unchanged, so this is not anonymization. Empty inputs still produce valid JSON and a header-only CSV. Output files must be distinct and must not overwrite inputs; no scoring/defaults, review decisions or CAS changes are introduced.

Generation defaults match NiceGUI's `SuggestionSettings`: all supported historical associations except `MOVED_FROM`/`REFERS_TO`; historical ancestor fallback, BM25 and exclusion-list BM25 enabled; ancestor limits 3 / 0.35; BM25 minimum score 1.5, lexical overlap 0, maximum candidates 5, tag boost 10%, and excluded FSN postfix `action`. SNOGIT evidence still requires an explicitly supplied processed cache. Backend API defaults are unchanged. Repeated `--association-type` / `--bm25-excluded-fsn-postfix` values replace defaults (empty postfix disables cleanup). Disable fallbacks with `--no-historical-ancestor-fallback`, `--no-blacklist-suggestions`, or `--no-semantic-bm25-fallback --no-blacklist-suggestions` together. Default alignment concerns candidate generation, not automatic review/approval thresholds.

Progress uses Click bars on stderr for historical/ancestor resolution and BM25's real processed-count callback. Loading, optional rule scanning, report writing and completion have phase messages; redirected output retains phase/count summaries without clinical text. Failed stages never report completion.

Opt-in `--concept-rules config/concept_rules.json --source-project SOURCE.zip` (or SQLite) activates the existing concept-rule scanner and additionally writes `<basename>.decisions.json`. Both arguments are required together. Rules scan all original annotations in the findings' recorded annotator scope/layers, not just findings; ID settings and SQLite scope are inherited. Missing layers metadata or a missing explicit SQLite scope are rejected. A recorded source filename must match. Source files remain read-only; active targets, overrides, original-ID/no-chaining and ambiguous-identity safeguards are reused. Output preflight also protects source/rules files and alias paths. The decisions artifact contains selected rule actions but no human document-review flags; it is not an implicit CAS write or human approval. Load the suggestions and then this decisions file in the GUI to inspect/save rule choices. It contains rule decisions only; generic suggestions are not accepted automatically. It can replace an existing review when explicitly restored, so save existing review first.

Important options:

- `--target-view policy|release`
- `--enforce-embedded-blacklist` for release mode
- `--custom-blacklist PATH` for release mode
- `--activate-historical-ancestor-fallback`
- `--ancestor-max-distance N` where negative disables the absolute limit
- `--ancestor-max-relative-distance R` where negative disables the relative limit
- `--semantic-bm25-fallback`
- `--bm25-semantic-tag-boost-percent P` (default 10, range 0–100; 0 disables the matching-FSN-tag score bonus). FSN tags are excluded from lexical matching, not from stored/displayed labels.
- `--use-snogit-cache processed_snogit_cache.hdf5`
- `--blacklist-suggestions` only with BM25 fallback

### Shared suggestion defaults

CLI, NiceGUI and Streamlit resolve optional `config/defaults.json` relative to the process working directory. The supplied file explicitly lists every supported default and preserves built-in values. Shared settings live under `suggestions`; GUI-only settings live under `gui.suggestions`. Precedence is built-in `SuggestionSettings` → partial JSON overrides → explicit CLI flags/UI edits. Configuration is cached per working directory; restart to reload. Existing GUI session/widget choices are not overwritten. Backend APIs do not read this file.

```json
{
  "schema_version": 1,
  "suggestions": {
    "bm25_min_score": 2.0,
    "ancestor_max_distance": null,
    "allowed_association_types": ["SAME_AS", "REPLACED_BY"],
    "bm25_excluded_fsn_postfixes": []
  },
  "gui": {
    "suggestions": {
      "snogit_bm25": true
    }
  }
}
```

All `SuggestionSettings` fields except `snogit_bm25` belong under shared `suggestions`. `snogit_bm25` belongs exclusively under `gui.suggestions`; putting it in the shared section is a configuration error. `gui` currently accepts only the `suggestions` subsection, which accepts only `snogit_bm25`. `snogit_bm25` (boolean, supplied default `true`) initializes the SNOGIT checkbox in both GUIs; `false` starts unchecked. Cache selection remains explicit. CLI SNOGIT is enabled only by `--use-snogit-cache PATH`, regardless of this GUI checkbox default; `true` never downloads, discovers or supplies a cache. Arrays replace rather than extend built-ins. Null disables an ancestor limit; empty postfix arrays disable cleanup. Unknown keys, wrong types, malformed JSON, unsupported versions and out-of-range values are errors with the config path, not silently ignored. An absent file retains built-ins. Effective settings remain recorded in generated artifacts.

`target_view` supports `policy`/`release`; `release_blacklist_mode` supports `none`, `embedded`, `custom`, `embedded+custom`. Custom modes still require a separately selected rule file (`--custom-blacklist` in CLI); file paths and credentials are not configuration defaults. Explicit `--no-enforce-embedded-blacklist` can override configured embedded exclusions. CLI help shows resolved defaults. In Docker, mount the config into `config/defaults.json` under the container working directory (typically `/app/config/defaults.json`). Policy-check settings, automatic approval and deployment are outside this configuration.

## Build annotation store

```bash
uv run build-annotation-store \
  --input /path/to/inception-export-zips-or-directory \
  --snomed-hdf5 concepts.hdf5 \
  --output semantic_snomed_annotations.sqlite \
  --replace
```

The command imports annotation, curation, and flat CAS views into one SQLite file. It normalizes document names, infers site and batch metadata from names such as `berlin_XMI_1-3.zip`, enriches known SCTIDs with FSN/semantic tag/active status from `/concepts`, keeps unknown SCTIDs with null metadata, stores a SHA-256 hash of each complete CAS document text for reproducibility, and reports missing batches. Full CAS document text is only stored with `--store-document-text`; covered text is always stored per annotation occurrence. Filename inference accepts `<SITE>_XMI_<PART>-<TOTAL>.zip` or `<SITE>_JSON_<PART>-<TOTAL>.zip`, corresponding `_flat_` variants, optional descriptive suffixes after the batch marker, and unsplit `<SITE>_XMI.zip` / `<SITE>_JSON.zip` forms. Use `--site`, `--batch-index`, and `--batch-total` for explicit overrides. The creation summary reports unknown identifiers as `Unknown SCTIDs: N (M missing/empty/null-like ids)` and failed CAS members as `Failed CAS members: N (of which serialized CAS: M)`; `.ser` members are unsupported and counted in the serialized-CAS subtotal.

Check an external plain-text document by content hash, without relying on document names:

```bash
uv run check-annotation-store-document \
  --store semantic_snomed_annotations.sqlite \
  --document /path/to/document.txt
```

A hash match means stored annotation offsets are applicable to that exact document text.

## One-step INCEpTION deployment

Dry-run/offline preparation:

```bash
uv run apply-decisions-to-inception \
  --source-project original-project.zip \
  --decisions reviewed-sanitization-decisions.json \
  --output-dir sanitized-inception-output
```

Use `--id-feature` and `--id-prefix` here as well when reviewed decisions should match/write IDs using a non-default annotation ID feature or prefix.

Real remote apply requires explicit `--apply` and connection settings:

```bash
uv run apply-decisions-to-inception \
  --source-project original-project.zip \
  --decisions reviewed-sanitization-decisions.json \
  --output-dir sanitized-inception-output \
  --inception-url http://localhost:8080 \
  --username USER \
  --password-env INCEPTION_PASSWORD \
  --annotation-user USER \
  --apply
```

# Safety defaults

- Deployment commands are dry-run by default.
- Passwords should be supplied through `--password-env` rather than `--password`.
- Source project ZIPs are not modified.
- INCEpTION remote project deletion/overwriting is not automated.

# Related concepts

- [RF2 to HDF5](/snomed-post-processing/workflows/rf2-to-hdf5.md)
- [Sanitization suggestions](/snomed-post-processing/workflows/sanitization-suggestions.md)
- [INCEpTION deployment](/snomed-post-processing/workflows/inception-deployment.md)
