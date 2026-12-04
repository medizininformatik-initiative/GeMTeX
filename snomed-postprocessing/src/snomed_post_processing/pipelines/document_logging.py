"""Document logging pipeline for INCEpTION/UIMA projects."""

from __future__ import annotations

import datetime
import json
import logging
import pathlib
import sys
from typing import Optional, Union

from ..cli import set_log_level
from ..annotation_source import is_annotation_store
from ..uima_processing.report_creation import create_log_from_annotation_store
from ..findings_io import write_critical_findings_json
from ..uima_processing import (
    CriticalFinding,
    create_log_from_results,
    get_annotator_names,
    process_inception_zip,
)
from ..inception import get_project_zip, prompt_for_names


def run_log_documents(
    process_path: str,
    lists_path: Optional[str],
    ip: str,
    port: Union[int, str],
    use_secure_protocol: bool,
    inception_username: Optional[str],
    inception_password: Optional[str],
    inception_project: Optional[str],
    log_level: str,
    keep_export: bool,
    omit_dump: bool,
    forbid_prompt: bool,
    annotation_type: tuple[str, ...],
    ignore_overlap_type: tuple[str, ...],
    ignore_overlap_mode: str,
    id_prefix: str = "http://snomed.info/id/",
    id_feature: str = "id",
    store_scope: Optional[str] = None,
    exclude_annotator: tuple[str, ...] = (),
    include_annotator: tuple[str, ...] = (),
):
    """Run the critical-document logging pipeline."""
    set_log_level(log_level)

    host = f"http{'s' if use_secure_protocol else ''}://{ip}:{port}"
    use_api = (
        inception_username is not None
        and inception_password is not None
        and inception_project is not None
    )
    store_input = is_annotation_store(pathlib.Path(process_path))
    if store_input and use_api:
        raise ValueError("SQLite input cannot be combined with INCEpTION API credentials.")
    try:
        project_zip = pathlib.Path(process_path).resolve() if store_input else get_project_zip(
            process_path,
            host,
            inception_username,
            inception_password,
            inception_project,
            False,
        )
    except Exception as e:
        logging.error(f"Error while getting project zip: '{e}'. Exiting.")
        sys.exit(-1)

    default_lists_path = (
        pathlib.Path(__file__).parents[3] / "data" / "gemtex_snomedct_codes_2024-04-01.hdf5"
    ).resolve()
    if lists_path is not None:
        lists_path_tmp = pathlib.Path(lists_path).resolve()
        if lists_path_tmp.exists() and lists_path_tmp.is_file():
            lists_path = lists_path_tmp
        else:
            logging.warning(
                f"The given list doesn't seem to exist or is not a file in hdf5 format: '{lists_path_tmp}'\nUsing default one."
            )
            lists_path = default_lists_path
    else:
        logging.info("No filter list given, using default one.")
        lists_path = default_lists_path

    if not lists_path.exists():
        logging.error(f"The given list doesn't exist: '{lists_path}'. Exiting.")
        sys.exit(-1)

    source_options = {"store_scope": store_scope} if store_input else {}
    import click
    from ..uima_processing.scope import normalize_annotators
    annotator_names, only_ser = get_annotator_names(project_zip, **source_options)
    if only_ser:
        raise click.ClickException("Java serialized CAS is unsupported; export JSON CAS or XMI instead.")
    available = set(normalize_annotators(annotator_names))
    included = set(normalize_annotators(include_annotator))
    excluded = set(normalize_annotators(exclude_annotator))
    for label, requested in (("included", included), ("excluded", excluded)):
        unknown = requested - available
        if unknown:
            logging.warning("Unknown %s annotator(s), ignored: %s", label, ", ".join(sorted(unknown)))
    if exclude_annotator:
        selected = available - excluded
        if available and not selected:
            raise click.ClickException("The exclusion list removes all available annotators.")
    elif include_annotator:
        selected = available & included
    elif not forbid_prompt:
        selected_names = prompt_for_names(annotator_names)
        selected = set(normalize_annotators(selected_names)) if selected_names is not None else available
    else:
        selected = available
    if not selected:
        logging.warning("No annotators selected; no annotations processed or reports written.")
        return
    names_filter = sorted(selected)

    output_path = (
        project_zip.parent
        / f"critical_documents_{datetime.datetime.today().strftime('%d-%m-%Y_%H-%M')}.md"
    )
    output_path_masked = output_path.with_suffix(".masked.md")

    erroneous_doc_count = 0
    dump_dictionary = None if omit_dump else {}
    critical_findings: list[CriticalFinding] = []
    if store_input or (result := process_inception_zip(
        project_zip,
        annotator_filter=names_filter,
        annotation_types=list(annotation_type),
        id_prefix=id_prefix,
        id_feature=id_feature,
        ignore_overlap_types=list(ignore_overlap_type),
        ignore_overlap_mode=ignore_overlap_mode,
    )):
        with (
            output_path.open("w", encoding="utf-8") as log_doc,
            output_path_masked.open("w", encoding="utf-8") as log_doc_masked,
        ):
            if store_input:
                erroneous_doc_count = create_log_from_annotation_store(
                    project_zip, log_doc, log_doc_masked, lists_path,
                    dump_dict=dump_dictionary, critical_findings=critical_findings,
                    annotator_filter=names_filter, annotation_types=list(annotation_type),
                    ignore_overlap_types=list(ignore_overlap_type),
                    ignore_overlap_mode=ignore_overlap_mode, **source_options,
                )
            else:
                erroneous_doc_count = create_log_from_results(
                    result, log_doc, log_doc_masked, lists_path, None, dump_dictionary,
                    critical_findings=critical_findings,
                )
        with output_path.with_suffix(".json").open("w") as json_file:
            json.dump(dump_dictionary, json_file, ensure_ascii=False, indent=2)

        critical_findings_output_path = output_path.with_name(
            output_path.stem.replace("critical_documents", "critical_findings")
            + ".json"
        )
        write_critical_findings_json(
            critical_findings,
            critical_findings_output_path,
            metadata={
                "command": "log-critical-documents",
                "annotators": names_filter,
                "lists_path": str(lists_path),
                "annotation_types": list(annotation_type),
                "ignore_overlap_types": list(ignore_overlap_type),
                "ignore_overlap_mode": ignore_overlap_mode,
                "id_prefix": id_prefix,
                "id_feature": id_feature,
                "annotation_source_file": project_zip.name,
                "store_scope": store_scope if store_input else None,
            },
        )
        logging.info(
            f"Critical findings JSON written to '{critical_findings_output_path.resolve()}'."
        )

    if not keep_export and use_api:
        logging.info(
            f"Removing temporary export of project '{project_zip.name}' from filesystem."
        )
        project_zip.unlink()

    print("-- Result --")
    if erroneous_doc_count > 0:
        logging.warning(
            f"{erroneous_doc_count:>4} critical document(s) found. See '{output_path.resolve()}' for details."
        )
    else:
        logging.info("No critical document(s) found.")
