# SNOMED Postprocessing

SNOMED Postprocessing checks SNOMED CT annotations in INCEpTION/UIMA exports against a materialized SNOMED HDF5 file. In policy mode, annotations are checked against inclusion/exclusion-list policy views. The tool reports annotations outside the inclusion list or on the exclusion list, can generate sanitization suggestions, and can apply reviewed replacement/delete decisions to a copied project ZIP.

The project can be used from the command line or through the default NiceGUI workspace. Streamlit remains available as an optional fallback frontend.

The usage of this program requires a SNOMED CT policy file (``hdf5`` format). You can either create it yourself with a SNOMED CT release archive (``zip``)
or with a SNOWSTORM instance - see below for instructions.  
For the GeMTeX project there is a working file here (restricted access):  
[Technik/Methodik > Technisches Dashboard > SNOMED CT Semantic Tag / Dashboard](https://confluence.imi.med.fau.de/download/attachments/317216732/gemtex_snomedct_codes_release20260401_policy20240401.hdf5?version=1&modificationDate=1788504062723&api=v2)

## Main workflows

### 1. Policy check / critical document logging

Input:
- an INCEpTION project export ZIP, or an INCEpTION project fetched through the API
- an inclusion/exclusion-list HDF5 file

Supported CAS formats in the export are JSON CAS and XMI. Java serialized CAS (`.ser`) exports are not supported. In INCEpTION, a suitable JSON CAS backup can be created via:

```text
Export > Export backup archive > Secondary format > UIMA CAS JSON 0.4.0
```

Output:
- `critical_documents_<date>.md`: markdown report with critical documents and findings
- `critical_documents_<date>.masked.md`: privacy-friendlier report with masked annotator/document names
- `critical_documents_<date>.json`: JSON dump of found concepts and offsets
- `critical_findings_<date>.json`: structured findings artifact used by the sanitization workflow

By default, findings are checked on the `gemtex.Concept` annotation layer. Faulty findings overlapping `webanno.custom.No_Human` are ignored for the critical-document count and reported separately. Both layer choices are configurable.

### 2. HDF5 policy creation

The HDF5 policy file can be created in two modes:

- **RF2 ZIP mode**: ingest a SNOMED CT RF2 release ZIP directly.
- **Snowstorm mode**: query concepts from a running Snowstorm instance.

The resulting HDF5 can contain:
- compact inclusion/exclusion-list policy views
- full concept metadata
- semantic tags
- historical associations
- optional ancestor data

Historical associations are needed for sanitization suggestions.

### 3. Sanitization suggestions and reviewed export

Input:
- a sanitization-ready HDF5 file
- a `critical_findings_*.json` file from the check step

Output:
- Markdown/JSON suggestion reports based on historical associations, optional ancestor fallback, and optional semantic BM25 fallback
- reviewed decisions JSON
- a copied, sanitized INCEpTION ZIP with reviewed replacements and deletions applied

Suggestion generation supports two target views and several fallback levels:

| Replacement requirement | Policy rules (`policy`) | Active release (`release`) |
|---|---|---|
| Concept exists and is active | Required | Required |
| Inclusion-list membership | Required | Not required |
| Exclusion-list enforcement | Required | Optional |

Both modes use the same materialized concept state in the loaded HDF5. For RF2 Full input, `--policy-date` determines that state, not just inclusion-list membership; switching modes does not load newer concepts from the source release. If omitted, the date defaults to the RF2 release date. RF2 Snapshot input only supports its snapshot date.

Policy rules restrict replacement targets to the stored inclusion list, which may contain selected subtrees. Active release also permits active concepts outside those subtrees. The policy check itself still uses the stored inclusion/exclusion lists in either mode.

| Suggestion source | Purpose |
|---|---|
| historical associations | preferred replacement source for inactive/outdated concepts |
| ancestor fallback | optional broader active ancestor when historical targets are unavailable |
| semantic BM25 | optional lexical fallback over SNOMED FSNs |
| processed SNOGIT cache | optional extra BM25 evidence from SNOGIT terms |

BM25 and SNOGIT are suggestion-only evidence. Candidates must still pass the selected target-view gates. The candidate maximum is a soft limit: ties at the cutoff are retained together, subject to explicit safety caps. Large first-place ties can be searched by SCTID/FSN in **Review & apply → Browse BM25 candidates**; select a row, click **Use selected candidate**, then save the review form. No tied candidate is preselected. Reached retrieval limits are reported because more candidates may exist; incomplete results cannot be automatically accepted. Regenerate suggestions to recover ties previously truncated by the old limit. The original INCEpTION ZIP is not modified.

## Python runtime

The project requires **Python 3.11.x**. NiceGUI is the default GUI and is installed with the standard dependencies. Streamlit is an optional fallback frontend:

```bash
# CLI and default NiceGUI workspace
uv sync --locked

# Also install the Streamlit fallback
uv sync --locked --extra streamlit
```

On Windows, select `.venv/Scripts/python.exe` in your IDE; on other systems use `.venv/bin/python`.

## CLI usage

The installed console commands are:

```bash
log-critical-documents
create-concepts-dump
summarize-hdf5
suggest-sanitization
build-snogit-cache
build-annotation-store
check-annotation-store-document
build-inception-shell-project
build-inception-upload-artifacts
deploy-inception-sanitized-project
apply-decisions-to-inception
list-branches
```

Use `--help` on any command for the complete option list.

### Run a local policy check

```bash
uv run log-critical-documents \
  --lists-path /path/to/gemtex_snomedct_codes.hdf5 \
  /path/to/inception-export.zip
```

For projects with multiple annotators, the interactive CLI asks whether to include all (default: no). Otherwise, it shows a sorted numbered list; enter comma-separated numbers such as `1,3`. Empty/invalid selections are retried, and EOF/Ctrl+C aborts rather than processing everyone. Zero or one annotator needs no prompt. This uses the existing Click dependency, not PyInquirer.

Non-interactive use, for example in Docker or CI:

```bash
uv run log-critical-documents \
  --forbid-prompt \
  --lists-path /path/to/gemtex_snomedct_codes.hdf5 \
  /path/to/inception-export.zip
```

Docker CLI example with local files mounted into `/app/data`:

```bash
docker run \
  --volume ./data:/app/data \
  --rm \
  ghcr.io/medizininformatik-initiative/gemtex/snomed-postprocessing:2.2.1 \
  log-critical-documents \
  --lists-path /app/data/gemtex_snomedct_codes.hdf5 \
  /app/data/inception-export.zip
```

The Docker entrypoint adds `--forbid-prompt` for `log-critical-documents`, so interactive annotator selection is not available in this Docker CLI mode.

For interactive ZIP/API or SQLite checks, decline **all annotators**, then choose `include` (default) or `exclude` and enter comma-separated numbers from the displayed list. Excluding everyone is rejected. For non-interactive checks, use repeatable `--include-annotator NAME` to select specific annotators, or `--exclude-annotator NAME` to process everyone else (e.g. `--include-annotator alice --include-annotator bob`). Matching ignores case/outer whitespace; explicit filters skip prompts and work with Docker/`--forbid-prompt`. A nonempty exclusion option overrides inclusion, not just subtracts from it. Unknown names produce warnings and are ignored. If no included names match, nothing is processed and no reports are written; excluding every available annotator remains an error. Findings metadata explicitly lists every selected/processed annotator, including when all are selected (rather than `annotators: []`).

### Run a policy check through the INCEpTION API

The INCEpTION user must have the `REMOTE` role. In this mode, `PROCESS_PATH` is a temporary export directory.

```bash
uv run log-critical-documents \
  --lists-path /path/to/gemtex_snomedct_codes.hdf5 \
  --ip INCEPTION_HOST \
  --port 8080 \
  --inception-username USER \
  --inception-password PASSWORD \
  --inception-project PROJECT_URL_SLUG \
  /path/to/temp/export-dir
```

### Configure checked and ignored annotation layers

```bash
uv run log-critical-documents \
  --lists-path /path/to/gemtex_snomedct_codes.hdf5 \
  --annotation-type gemtex.Concept \
  --annotation-type another.Layer \
  --ignore-overlap-type webanno.custom.No_Human \
  --ignore-overlap-mode overlap \
  /path/to/inception-export.zip
```

Supported ignore modes are `overlap`, `covered-by`, `contains`, and `exact`.

SNOMED IDs are read from a configurable string feature on the target layer. The default feature is `id` and the default prefix is `http://snomed.info/id/`. Use `--id-feature` for custom feature names and `--id-prefix ""` for plain SCTIDs:

```bash
uv run log-critical-documents \
  --lists-path /path/to/gemtex_snomedct_codes.hdf5 \
  --annotation-type webanno.custom.MyConcept \
  --id-feature snomedId \
  --id-prefix "" \
  /path/to/inception-export.zip
```

### Create an HDF5 policy from an RF2 ZIP
For the following three commands:
if you don't supply a SNOMED CT code as starting point as the positional argument,
it defaults to the SNOMED CT root code (``138875005``)


```bash
uv run create-concepts-dump \
  --zip /path/to/SnomedCT_Release_INT.zip \
  --output /path/to/gemtex_snomedct_codes.hdf5 \
  --policy-date YYYYMMDD \
  --include-ancestors \
  --dump-mode version
```

Create an exclusion-list policy by semantic tags or root codes:

```bash
uv run create-concepts-dump \
  --zip /path/to/SnomedCT_Release_INT.zip \
  --output /path/to/gemtex_snomedct_codes.hdf5 \
  --policy-date YYYYMMDD \
  --dump-mode semantic \
  --filter-list /path/to/blacklist_filter_tags.txt
```

Create both exclusion-list and inclusion-list policy in one run:

```bash
uv run create-concepts-dump \
  --zip /path/to/SnomedCT_Release_INT.zip \
  --output /path/to/gemtex_snomedct_codes.hdf5 \
  --policy-date YYYYMMDD \
  --include-ancestors \
  --dump-mode version \
  --filter-list /path/to/blacklist_filter_tags.txt
```

### Create an HDF5 policy from Snowstorm
This will take a very long time, since it queries the API repeatedly ofr nearly all codes.
If possible at all, please use a RELEASE zip (see above).
```bash
uv run create-concepts-dump \
  --ip SNOWSTORM_HOST \
  --port 8080 \
  --branch MAIN/YYYY-MM-DD \
  --dump-mode version
```

For semantic/exclusion-list dumps, provide one or more `--filter-list` values or a filter-list file.

### Inspect an HDF5 file

```bash
uv run summarize-hdf5 /path/to/gemtex_snomedct_codes.hdf5
uv run summarize-hdf5 --markdown /path/to/gemtex_snomedct_codes.hdf5
```

### Generate sanitization suggestions

Policy-view suggestions use the HDF5 inclusion/exclusion-list policy:

```bash
uv run suggest-sanitization \
  --lists-path /path/to/gemtex_snomedct_codes.hdf5 \
  --critical-findings /path/to/critical_findings.json
```

By default, this writes timestamped files beside the findings JSON (local run time, `DD-MM-YYYY_HH-MM`, like the policy reports). Optionally set a fixed basename with `--output /path/to/my-suggestions` (no timestamp is added; format extensions are appended, not replaced):
- `sanitization_suggestions_<timestamp>.md`: the Markdown report.
- `sanitization_suggestions_<timestamp>.json`: complete suggestions and settings, ready to load in the GUI.
- `sanitization_suggestions_<timestamp>.masked.csv`: the overview table with document/annotator names replaced by numbered aliases.

Progress is shown for historical/ancestor resolution, BM25 processing, and report writing (phase/count messages also appear when output is redirected).

To additionally activate explicit concept rules, provide both the rules JSON and original source ZIP/SQLite:

```bash
uv run suggest-sanitization \
  --lists-path /path/to/gemtex_snomedct_codes.hdf5 \
  --critical-findings /path/to/critical_findings.json \
  --concept-rules config/concept_rules.json \
  --source-project /path/to/original-project.zip
```

This also writes `sanitization_suggestions_<timestamp>.decisions.json` with selected rule actions for review, not human-approved document flags. Load the suggestions JSON in the GUI, then restore this decisions JSON to review/save the rules before write-back. Rules scan original annotations (including ones absent from findings), inherit the findings' annotator scope, layers and ID settings, and never modify the source. SQLite rule scans also require the findings' explicit `store_scope`. Rule targets and override settings use the existing rule validation; no rules run unless requested.

The JSON retains original identities and full candidate evidence. CSV masking does **not** remove names or other identifying information from clinical/free text; it is not full anonymization. Output paths must not collide with input files.

Release-view suggestions do not require inclusion-list membership and allow any active concept by default:

```bash
uv run suggest-sanitization \
  --lists-path /path/to/gemtex_snomedct_codes.hdf5 \
  --critical-findings /path/to/critical_findings.json \
  --target-view release
```

Release-view exclusion-list rules are opt-in:

| Options | Effective release-view rule |
|---|---|
| none | active concept |
| `--enforce-embedded-blacklist` | active AND not in embedded HDF5 exclusion list |
| `--custom-blacklist PATH` | active AND not in custom exclusion list |
| both | active AND not in either exclusion list |

A custom exclusion-list file uses the same format as RF2 exclusion-list ingestion: numeric SCTID lines exclude the concept and descendants; non-numeric lines exclude by FSN semantic tag.

Optional shared suggestion defaults live in [`config/defaults.json`](config/defaults.json), resolved relative to the working directory. CLI, NiceGUI and Streamlit use built-ins → JSON overrides → explicit flags/UI choices. Missing files preserve built-ins; invalid files fail with an actionable error. Restart after editing (GUI choices are not reset). The supplied file explicitly lists every supported default under schema version 1. `suggestions` holds shared CLI/GUI settings using `SuggestionSettings` field names; use `null` to disable ancestor limits and arrays for association types/postfixes. GUI-only defaults live separately under `gui.suggestions`: `snogit_bm25` defaults to `true` and initializes the SNOGIT checkbox in both GUIs; set it to `false` to start unchecked. Partial files are also supported; omitted entries use built-ins. A compatible cache is still required. CLI SNOGIT is enabled only by explicit `--use-snogit-cache`, regardless of this checkbox default. Configured custom release exclusions require an explicitly selected rules file. Docker can mount the file at `/app/config/defaults.json` when `/app` is its working directory. Automatic review, policy-check defaults and deployment are unaffected. See the [CLI knowledge guide](okf/snomed-post-processing/interfaces/cli.md#shared-suggestion-defaults).

CLI suggestion defaults match NiceGUI: historical associations include all supported types except `MOVED_FROM`/`REFERS_TO`; historical ancestor fallback and BM25 (including exclusion-list findings) are enabled. BM25 defaults are minimum score **1.5**, lexical overlap **0**, **5** candidates, and FSN postfix exclusion **`action`**. SNOGIT still requires an explicit `--use-snogit-cache PATH`. Repeated `--association-type` or `--bm25-excluded-fsn-postfix` values replace their defaults; pass an empty postfix to disable cleanup. Use `--no-historical-ancestor-fallback`, `--no-blacklist-suggestions`, or both `--no-semantic-bm25-fallback --no-blacklist-suggestions` to disable those fallbacks. These generate suggestions, not approved decisions.

Semantic BM25 fallback can be combined with either target view. It ranks SNOMED FSNs lexically and only keeps candidates that pass the selected policy/release gates. Trailing FSN semantic tags such as `(finding)` are excluded from word matching and lexical overlap; full FSNs and clinical parentheses are preserved.

Matching source/candidate tags still receive a separate **10% score boost** by default. Change it via **Advanced suggestion settings → Matching semantic-tag boost (%)** or `--bm25-semantic-tag-boost-percent P` (0–100; 0 disables the boost). Regenerate suggestions after changing scoring settings and reassess automatic-acceptance thresholds. Existing processed SNOGIT caches need no rebuild for this FSN-only change.

For example:

```bash
uv run suggest-sanitization \
  --lists-path /path/to/gemtex_snomedct_codes.hdf5 \
  --critical-findings /path/to/critical_findings.json \
  --semantic-bm25-fallback
```

To use SNOGIT terms as additional BM25 evidence, first build a processed SNOGIT cache from a SNOGIT ZIP, or from a single SNOGIT `.dat` file, and the same main HDF5:

```bash
uv run build-snogit-cache \
  --hdf5 /path/to/gemtex_snomedct_codes.hdf5 \
  --snogit-source /path/to/SNOGIT.zip \
  --output /path/to/processed_snogit_cache.hdf5
```

For backwards compatibility, `--snogit-zip` is still accepted as an alias for `--snogit-source`. By default, cache creation uses the newest general `SNOGIT_*.dat` member in ZIP inputs. To include specific `.dat` members from a ZIP instead, pass `--snogit-member` one or more times, for example to add ELGA or Latin term files. If you already have just one `.dat` file, pass it directly via `--snogit-source`; no member selection is needed.

Then pass that processed cache during suggestion generation:

```bash
uv run suggest-sanitization \
  --lists-path /path/to/gemtex_snomedct_codes.hdf5 \
  --critical-findings /path/to/critical_findings.json \
  --semantic-bm25-fallback \
  --use-snogit-cache /path/to/processed_snogit_cache.hdf5
```

`suggest-sanitization` does not parse raw SNOGIT ZIP/`.dat` files or create caches; use `build-snogit-cache` for that step.

### Apply reviewed decisions and deploy to INCEpTION

The recommended deployment workflow is the one-step command:

```bash
uv run apply-decisions-to-inception \
  --source-project /path/to/original-inception-project.zip \
  --decisions /path/to/reviewed_sanitization_decisions.json \
  --output-dir /path/to/sanitized-inception-output
```

This is a dry-run/offline preparation by default. It does not contact or modify INCEpTION unless connection options and `--apply` are supplied.

It creates:

```text
/path/to/sanitized-inception-output/
  <source-name>-sanitized-shell.zip
  inception-upload-artifacts/
    *.json / *.xmi
    inception-upload-artifacts-report.json
  inception-sanitized-deployment-report.json
  inception-apply-decisions-upload-report.json
```

The original project ZIP is not modified. Reviewed decisions are applied to the original project ZIP, producing flattened sanitized CAS upload artifacts. These artifacts are repaired for INCEpTION remote-upload compatibility, including complete non-overlapping `Sentence` coverage of non-whitespace text so the sentence-based editor can load them.

To actually import the shell project and upload the sanitized CAS artifacts, pass INCEpTION credentials and explicit `--apply`:

```bash
export INCEPTION_PASSWORD='...'
uv run apply-decisions-to-inception \
  --source-project /path/to/original-inception-project.zip \
  --decisions /path/to/reviewed_sanitization_decisions.json \
  --output-dir /path/to/sanitized-inception-output \
  --inception-url http://localhost:8080 \
  --username USER \
  --password-env INCEPTION_PASSWORD \
  --annotation-user USER \
  --apply
```

Use `--check-connection` without `--apply` to authenticate and verify that the INCEpTION instance is reachable while still avoiding remote writes.  
Instead of `--password-env` you can use plain `--password` without an environment file, as well.

The lower-level commands are also available if you want to run the workflow step by step:

```bash
uv run build-inception-shell-project \
  --source-project /path/to/original-inception-project.zip \
  --output-project-shell /path/to/sanitized-shell.zip

uv run build-inception-upload-artifacts \
  --source-project /path/to/original-inception-project.zip \
  --decisions /path/to/reviewed_sanitization_decisions.json \
  --output-dir /path/to/inception-upload-artifacts

uv run deploy-inception-sanitized-project \
  --shell-project /path/to/sanitized-shell.zip \
  --upload-artifacts-dir /path/to/inception-upload-artifacts
```

`deploy-inception-sanitized-project` is also dry-run by default and requires `--apply` for remote writes.

### Build a SQLite annotation store

Create one merged SQLite database from one or more INCEpTION export ZIPs or a directory of ZIPs. Both annotation and curation views are imported. Site and batch metadata are inferred from filenames such as `berlin_XMI_1-3.zip` (site: berlin, batch 1 of 3); missing batches are reported and can be appended later. Accepted naming forms include `<SITE>_XMI_<PART>-<TOTAL>.zip` or `<SITE>_JSON_<PART>-<TOTAL>.zip`, corresponding `_flat_` variants, optional suffixes such as `berlin_XMI_1-3_reviewed.zip`, and unsplit `<SITE>_XMI.zip` / `<SITE>_JSON.zip`. Use `--site`, `--batch-index`, and `--batch-total` for explicit overrides.

```bash
uv run build-annotation-store \
  --input /path/to/inception-exports \
  --snomed-hdf5 /path/to/gemtex_snomedct_codes.hdf5 \
  --output semantic_snomed_annotations.sqlite \
  --replace
```

By default, annotation provenance, offsets, covered text, SCTID, FSN, semantic tag, active status, and a SHA-256 hash of the complete CAS document text are stored. Full CAS document text can be stored explicitly with `--store-document-text`.

For later CAS write-back/INCEpTION review, add **`--store-cas` when creating a new store**. This preserves complete JSONCAS/XMI payloads, project configuration when available, and SHA-256-deduplicated type systems; it also stores full document text. Different type systems remain separate. Existing stores are not upgraded; appending to a CAS-enabled store requires the flag again. The extra data contains clinical text and all original annotation features.

Check policy directly from the read-only store (no `--store-cas` required):

```bash
uv run log-critical-documents semantic_snomed_annotations.sqlite \
  --store-scope 1:annotation --lists-path /path/to/gemtex_snomedct_codes.hdf5 \
  --forbid-prompt --no-ignore-overlap
```

`--store-scope EXPORT_ID:VIEW_KIND` selects stored views: `1:annotation` means annotation views from export ID 1, while `'*:annotation'` selects that kind across all exports. Omission selects all exports only when there is one view kind; the same document/annotator in different exports is processed separately using `export_id`. Duplicate views within one export still require a narrower view scope. Both GUIs keep review sections/flags separate by export, and masked suggestion CSVs include an aliased Export column. CAS write-back still requires one matching export. Find IDs/kinds with **Inspect SQLite scopes** in the GUI or the [read-only SQL query](okf/snomed-post-processing/interfaces/cli.md#understanding---store-scope). `--no-ignore-overlap` disables the default `No_Human` ignore layer; omit it when that layer is stored and should suppress findings. Pass the resulting findings JSON to `suggest-sanitization` for suggestions and masked CSV.

Restore one export's CAS into a new workspace ZIP:

```bash
uv run restore-annotation-store-cas \
  --store semantic_snomed_annotations.sqlite \
  --store-scope 1:annotation \
  --output restored-project.zip
```

Use this ZIP with the existing INCEpTION shell/artifact workflow, **not as a native full-project backup**. Alternatively, `apply-decisions-to-inception --source-project STORE.sqlite --store-scope 1:annotation ...` restores temporarily and applies reviewed decisions directly; it remains offline unless `--apply` is supplied. If the original export had no project configuration, supply `--project-template original-project.zip`.

Write-back of decisions carrying `export_id` requires the matching SQLite source and one export; mismatched IDs or applying those decisions directly to a ZIP are rejected. Legacy decisions without export IDs remain supported. Validation does not modify the source store or the reviewed decisions.

Check whether an external plain-text document is represented in the store by content hash. This deliberately does not rely on document names.

```bash
uv run check-annotation-store-document \
  --store semantic_snomed_annotations.sqlite \
  --document /path/to/document.txt
```

If the SHA-256 hash matches a stored `document_text_hash`, annotation offsets are applicable to that exact text content.

## GUI usage

### Start the GUI

From the repository root, start the default project-authored **workspace** frontend:

```bash
uv run src/snomed_post_processing/gui/app.py --show
```

Or use Docker, then open `http://localhost:8501`:

```bash
docker run --rm -p HOST_PORT:8501 \
  ghcr.io/medizininformatik-initiative/gemtex/snomed-postprocessing:2.2.1 \
  start-gui
```

The Docker convenience script is `bash start-gui.sh 8501`. The frontend can also be selected explicitly as NiceGUI:

```bash
uv run src/snomed_post_processing/gui/app.py --frontend nicegui --show
```

To use the previous Streamlit frontend:

```bash
uv run src/snomed_post_processing/gui/app.py --frontend streamlit
```

Streamlit enables fast reruns by default. Changing a widget while a long-running policy
check is active can interrupt that run and return the page to its idle state without a
policy result. Avoid changing controls during processing, or disable fast reruns:

```bash
uv run src/snomed_post_processing/gui/app.py --frontend streamlit --runner.fastReruns=false
```

During frontend development, add `--reload` to restart automatically when Python or
CSS files under `src/snomed_post_processing` change. Reloading discards uploaded files,
in-memory review state and unsaved decisions, and interrupts running background jobs;
it remains disabled by default.

See the general [GUI notes](src/snomed_post_processing/gui/README.md) and the detailed [user guide](docs/user-guide.md#workspace-frontend). Preserved SQLite CAS can be downloaded there as an offline INCEpTION review package; reviewed ZIP/API projects support sanitized-ZIP preparation and explicit new-project deployment.

### Workflow

1. **Check policy:** Select the annotation source and HDF5 policy file, choose annotators/layers, and run the check. Download reports and findings JSON.
2. **Sanitization suggestions:** Use current-session or saved findings, configure rules and optional fallback methods, and generate suggestions. You can also load suggestions JSON from an earlier run; the overview appears in this tab.
3. **Review & apply:** Review replacements, save/load reviewed decisions, then explicitly export a sanitized ZIP or run the INCEpTION deployment pipeline. Reviewing choices alone does not modify the input project.

**Annotator selection applies to every step.** Empty means all annotators. Excluded annotators remain unchanged in local ZIP exports and are omitted from uploads. Changing scope can discard pending choices and reset review progress. Save reviewed decisions before loading different suggestions, which resets generic review choices.

## Notes

- The policy check can take a while on large projects or large policy files.
- A default HDF5 path is attempted when `--lists-path` is omitted, but providing the policy file explicitly is recommended.
- Use masked markdown reports when sharing results outside a protected environment.

## Addendum: user guide

See the [user guide](docs/user-guide.md) for detailed explanations of results and
warnings, starting with [SNOGIT retrieval limits](docs/user-guide.md#snogit-retrieval-limits).
