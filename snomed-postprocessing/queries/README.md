# SQL queries

Reusable annotation-store queries live in [`annotation-store/`](annotation-store/).

```bash
uv run sql-query --param n=20 STORE.sqlite queries/annotation-store/top_sctids.sql
```

Documentation in the local knowledge store:

- [Query cookbook](../okf/snomed-post-processing/queries/annotation-store.md): queries, parameters, defaults, and table/JSON/CSV output.
- [SQLite schema](../okf/snomed-post-processing/data/annotation-store-sqlite.md): tables, relationships, deduplication, and optional CAS preservation.
- [Store input and scopes](../okf/snomed-post-processing/data/annotation-store-input.md): export/view scopes and validation.
- [Build/query workflow](../okf/snomed-post-processing/workflows/annotation-store.md).

The supplied queries target schema-v2 stores. Counts generally refer to deduplicated `annotations`; counting annotator/site occurrences requires joining `annotation_occurrence_links`, `annotation_views`, and `exports`.
