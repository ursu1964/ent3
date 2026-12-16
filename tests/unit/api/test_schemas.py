from __future__ import annotations

import json
from uuid import uuid4

import pytest
from pydantic import ValidationError

from ent3.api.schemas import (
    DocumentAnalysisResult,
    DuplicateJSONFieldError,
    RequestJSONError,
    SubmissionRequest,
    parse_submission_json,
)


def _document_request() -> dict[str, object]:
    return {
        "schema_version": "1.0",
        "task_type": "document_analysis",
        "input": {
            "source": {"resource_id": str(uuid4()), "version_id": str(uuid4())},
            "question": "Summarize this document.",
        },
    }


@pytest.mark.parametrize(
    "body",
    [
        _document_request,
        lambda: {
            "schema_version": "1.0",
            "task_type": "summarization",
            "input": {
                "source": {"resource_id": str(uuid4()), "version_id": str(uuid4())},
                "style": "concise",
            },
        },
        lambda: {
            "schema_version": "1.0",
            "task_type": "structured_extraction",
            "input": {
                "source": {"resource_id": str(uuid4()), "version_id": str(uuid4())},
                "fields": [{"name": "date", "value_type": "date"}],
            },
        },
        lambda: {
            "schema_version": "1.0",
            "task_type": "reasoning",
            "input": {
                "sources": [{"resource_id": str(uuid4()), "version_id": str(uuid4())}],
                "question": "Compare the documents.",
            },
        },
        lambda: {
            "schema_version": "1.0",
            "task_type": "source_code_analysis",
            "input": {
                "repository_id": str(uuid4()),
                "revision": "a" * 40,
                "paths": ["src/main.py"],
                "question": "Review this file.",
            },
        },
    ],
)
def test_all_approved_task_classes_parse(body) -> None:
    parsed = SubmissionRequest.model_validate(body())
    assert parsed.schema_version == "1.0"


def test_json_boundary_rejects_duplicate_members_at_any_depth() -> None:
    duplicate_top = b'{"schema_version":"1.0","schema_version":"1.0"}'
    duplicate_nested = (
        b'{"schema_version":"1.0","task_type":"document_analysis",'
        b'"input":{"source":{"resource_id":"00000000-0000-0000-0000-000000000001",'
        b'"resource_id":"00000000-0000-0000-0000-000000000002",'
        b'"version_id":"00000000-0000-0000-0000-000000000003"},"question":"q"}}'
    )
    with pytest.raises(DuplicateJSONFieldError):
        parse_submission_json(duplicate_top)
    with pytest.raises(DuplicateJSONFieldError):
        parse_submission_json(duplicate_nested)


def test_json_depth_and_integer_parser_failures_are_controlled() -> None:
    deeply_nested = b'{"input":' + b"[" * 40 + b"0" + b"]" * 40 + b"}"
    with pytest.raises(RequestJSONError, match="nesting limit"):
        parse_submission_json(deeply_nested)
    oversized_integer = b'{"value":' + b"9" * 5_000 + b"}"
    with pytest.raises(RequestJSONError, match="integer"):
        parse_submission_json(oversized_integer)


def test_unknown_fields_and_task_source_mismatch_are_rejected() -> None:
    body = _document_request()
    body["caller_scope"] = "forbidden"
    with pytest.raises(ValidationError):
        SubmissionRequest.model_validate(body)

    body = _document_request()
    body["task_type"] = "source_code_analysis"
    with pytest.raises(ValidationError):
        SubmissionRequest.model_validate(body)


@pytest.mark.parametrize(
    "path",
    ["/absolute/file", "../secret", "src/../secret", "src//file", "src\\file", "C:/file", ""],
)
def test_source_code_paths_reject_absolute_or_noncanonical_paths(path: str) -> None:
    body = {
        "schema_version": "1.0",
        "task_type": "source_code_analysis",
        "input": {
            "repository_id": str(uuid4()),
            "revision": "a" * 40,
            "paths": [path],
            "question": "question",
        },
    }
    with pytest.raises(ValidationError):
        SubmissionRequest.model_validate(body)


def test_request_limits_and_canonical_uuid_are_enforced() -> None:
    body = _document_request()
    body["input"]["source"]["resource_id"] = "00000000-0000-0000-0000-00000000000A"
    with pytest.raises(ValidationError):
        SubmissionRequest.model_validate(body)

    body = _document_request()
    body["input"]["question"] = "x" * 4_001
    with pytest.raises(ValidationError):
        SubmissionRequest.model_validate(body)

    with pytest.raises(RequestJSONError):
        parse_submission_json(b" " * 65_537)

    with pytest.raises(RequestJSONError):
        parse_submission_json(
            b'{"schema_version":"1.0","task_type":"document_analysis","input":{"source":{"resource_id":"00000000-0000-0000-0000-000000000001","version_id":"00000000-0000-0000-0000-000000000002"},"question":NaN}}'
        )


def test_extraction_fields_are_bounded_and_unique() -> None:
    body = {
        "schema_version": "1.0",
        "task_type": "structured_extraction",
        "input": {
            "source": {"resource_id": str(uuid4()), "version_id": str(uuid4())},
            "fields": [
                {"name": "same", "value_type": "string"},
                {"name": "same", "value_type": "number"},
            ],
        },
    }
    with pytest.raises(ValidationError):
        SubmissionRequest.model_validate(body)


def test_document_bindings_and_repository_paths_cannot_be_duplicated() -> None:
    source_id = str(uuid4())
    version_id = str(uuid4())
    reasoning = {
        "schema_version": "1.0",
        "task_type": "reasoning",
        "input": {
            "sources": [
                {"resource_id": source_id, "version_id": version_id},
                {"resource_id": source_id, "version_id": version_id},
            ],
            "question": "Compare.",
        },
    }
    with pytest.raises(ValidationError):
        SubmissionRequest.model_validate(reasoning)

    source_code = {
        "schema_version": "1.0",
        "task_type": "source_code_analysis",
        "input": {
            "repository_id": str(uuid4()),
            "revision": "a" * 40,
            "paths": ["src/main.py", "src/main.py"],
            "question": "Review.",
        },
    }
    with pytest.raises(ValidationError):
        SubmissionRequest.model_validate(source_code)


def test_json_serialization_helper_keeps_contract_shape() -> None:
    request = parse_submission_json(json.dumps(_document_request()).encode())
    assert request.task_type == "document_analysis"


def test_request_and_result_arrays_are_deeply_immutable_but_serialize_as_arrays() -> None:
    request = {
        "schema_version": "1.0",
        "task_type": "reasoning",
        "input": {
            "sources": [
                {
                    "resource_id": "00000000-0000-0000-0000-000000000001",
                    "version_id": "00000000-0000-0000-0000-000000000002",
                }
            ],
            "question": "compare",
        },
    }
    parsed = SubmissionRequest.model_validate(request)
    assert isinstance(parsed.input.sources, tuple)
    assert isinstance(parsed.model_dump(mode="json")["input"]["sources"], list)
    with pytest.raises(AttributeError):
        parsed.input.sources.append(parsed.input.sources[0])

    result = DocumentAnalysisResult.model_validate({"answer": "answer", "evidence": []})
    assert result.evidence == ()
    assert isinstance(result.model_dump(mode="json")["evidence"], list)
