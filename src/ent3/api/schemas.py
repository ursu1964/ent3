"""Strict P01-T04 request and response schemas.

This module validates contract shape only. It does not authenticate callers, authorize actions,
resolve source aliases, or choose providers and models.
"""

from __future__ import annotations

import json
import math
import ntpath
import re
from pathlib import PurePosixPath
from typing import Annotated, Literal
from uuid import UUID

from pydantic import (
    AfterValidator,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    StrictBool,
    StrictFloat,
    StrictInt,
    StrictStr,
    TypeAdapter,
    field_validator,
    model_validator,
)

MAX_SUBMISSION_BYTES = 65_536
MAX_JSON_DEPTH = 32
MAX_OBJECT_MEMBERS = 256
MAX_ARRAY_ITEMS = 100
MAX_API_STRING_BYTES = 16_384


def _freeze_json_array(value: object) -> tuple[object, ...]:
    if isinstance(value, (list, tuple)):
        return tuple(value)
    raise ValueError("value must be a JSON array")


type FrozenArray[T] = Annotated[tuple[T, ...], BeforeValidator(_freeze_json_array)]


class RequestJSONError(ValueError):
    """A request body is not valid UTF-8 JSON or violates JSON object rules."""


class DuplicateJSONFieldError(RequestJSONError):
    """A JSON object contains the same field name more than once."""


def _canonical_uuid(value: object) -> UUID:
    if isinstance(value, UUID):
        return value
    if not isinstance(value, str):
        raise ValueError("identifier must be a canonical UUID string")
    try:
        parsed = UUID(value)
    except (ValueError, AttributeError) as exc:
        raise ValueError("identifier must be a canonical UUID string") from exc
    if str(parsed) != value:
        raise ValueError("identifier must use lowercase canonical UUID encoding")
    return parsed


type CanonicalUUID = Annotated[UUID, BeforeValidator(_canonical_uuid)]


def validate_repository_path(value: str) -> str:
    """Validate a canonical, bounded, repository-relative POSIX path without rewriting it."""
    if not isinstance(value, str):
        raise ValueError("repository path must be a string")
    try:
        encoded = value.encode("utf-8", errors="strict")
    except UnicodeEncodeError as exc:
        raise ValueError("repository path must be valid UTF-8") from exc
    if not value or len(encoded) > 512:
        raise ValueError("repository path must contain 1 to 512 UTF-8 bytes")
    if "\x00" in value or "\\" in value:
        raise ValueError("repository path contains a forbidden separator or NUL")
    drive, _ = ntpath.splitdrive(value)
    path = PurePosixPath(value)
    if drive or path.is_absolute():
        raise ValueError("repository path must be relative")
    if any(part in {"", ".", ".."} for part in value.split("/")):
        raise ValueError("repository path must be normalized and contain no traversal")
    if path.as_posix() != value:
        raise ValueError("repository path must be normalized")
    return value


type RepositoryPath = Annotated[StrictStr, AfterValidator(validate_repository_path)]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)


class DocumentVersionRef(StrictModel):
    resource_id: CanonicalUUID
    version_id: CanonicalUUID


class DocumentAnalysisInput(StrictModel):
    source: DocumentVersionRef
    question: StrictStr

    @field_validator("question")
    @classmethod
    def question_byte_limit(cls, value: str) -> str:
        try:
            length = len(value.encode("utf-8", errors="strict"))
        except UnicodeEncodeError as exc:
            raise ValueError("question must be valid UTF-8") from exc
        if length > 4_000:
            raise ValueError("question exceeds 4,000 UTF-8 bytes")
        return value


class SummarizationInput(StrictModel):
    source: DocumentVersionRef
    style: Literal["concise", "detailed", "bullet_points"]


class ExtractionFieldRequest(StrictModel):
    name: StrictStr
    value_type: Literal["string", "number", "boolean", "date"]

    @field_validator("name")
    @classmethod
    def field_name_bytes(cls, value: str) -> str:
        try:
            length = len(value.encode("utf-8", errors="strict"))
        except UnicodeEncodeError as exc:
            raise ValueError("field name must be valid UTF-8") from exc
        if not 1 <= length <= 64:
            raise ValueError("field name must contain 1 to 64 UTF-8 bytes")
        return value


class StructuredExtractionInput(StrictModel):
    source: DocumentVersionRef
    fields: FrozenArray[ExtractionFieldRequest] = Field(min_length=1, max_length=50)

    @model_validator(mode="after")
    def unique_field_names(self) -> StructuredExtractionInput:
        names = [item.name for item in self.fields]
        if len(set(names)) != len(names):
            raise ValueError("extraction field names must be unique")
        return self


class ReasoningInput(StrictModel):
    sources: FrozenArray[DocumentVersionRef] = Field(min_length=1, max_length=20)
    question: StrictStr

    @field_validator("question")
    @classmethod
    def question_byte_limit(cls, value: str) -> str:
        try:
            length = len(value.encode("utf-8", errors="strict"))
        except UnicodeEncodeError as exc:
            raise ValueError("question must be valid UTF-8") from exc
        if length > 4_000:
            raise ValueError("question exceeds 4,000 UTF-8 bytes")
        return value

    @model_validator(mode="after")
    def unique_source_references(self) -> ReasoningInput:
        references = [(item.resource_id, item.version_id) for item in self.sources]
        if len(set(references)) != len(references):
            raise ValueError("reasoning source references must be unique")
        return self


class SourceCodeAnalysisInput(StrictModel):
    repository_id: CanonicalUUID
    revision: StrictStr
    paths: FrozenArray[RepositoryPath] = Field(min_length=1, max_length=20)
    question: StrictStr

    @field_validator("revision")
    @classmethod
    def full_git_object_id(cls, value: str) -> str:
        if not re.fullmatch(r"(?:[0-9a-f]{40}|[0-9a-f]{64})", value):
            raise ValueError("revision must be a full lowercase Git object ID")
        return value

    @field_validator("question")
    @classmethod
    def question_byte_limit(cls, value: str) -> str:
        try:
            length = len(value.encode("utf-8", errors="strict"))
        except UnicodeEncodeError as exc:
            raise ValueError("question must be valid UTF-8") from exc
        if length > 4_000:
            raise ValueError("question exceeds 4,000 UTF-8 bytes")
        return value

    @model_validator(mode="after")
    def unique_paths(self) -> SourceCodeAnalysisInput:
        if len(set(self.paths)) != len(self.paths):
            raise ValueError("repository paths must be unique")
        return self


type TaskType = Literal[
    "document_analysis",
    "summarization",
    "structured_extraction",
    "reasoning",
    "source_code_analysis",
]
type TaskInput = (
    DocumentAnalysisInput
    | SummarizationInput
    | StructuredExtractionInput
    | ReasoningInput
    | SourceCodeAnalysisInput
)

_INPUT_MODELS: dict[str, type[StrictModel]] = {
    "document_analysis": DocumentAnalysisInput,
    "summarization": SummarizationInput,
    "structured_extraction": StructuredExtractionInput,
    "reasoning": ReasoningInput,
    "source_code_analysis": SourceCodeAnalysisInput,
}


class SubmissionRequest(StrictModel):
    schema_version: Literal["1.0"]
    task_type: TaskType
    input: TaskInput

    @model_validator(mode="before")
    @classmethod
    def parse_class_specific_input(cls, value: object) -> object:
        if not isinstance(value, dict):
            return value
        task_type = value.get("task_type")
        model = _INPUT_MODELS.get(task_type) if isinstance(task_type, str) else None
        if model is None or "input" not in value:
            return value
        parsed = model.model_validate(value["input"])
        return {**value, "input": parsed}

    @model_validator(mode="after")
    def require_task_input_match(self) -> SubmissionRequest:
        expected = _INPUT_MODELS[self.task_type]
        if not isinstance(self.input, expected):
            raise ValueError("input schema does not match task_type")
        return self


def _reject_duplicate_pairs(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise DuplicateJSONFieldError("duplicate JSON object field")
        result[key] = value
    return result


def _reject_non_json_constant(value: str) -> object:
    raise RequestJSONError(f"non-JSON numeric constant is not allowed: {value}")


def _parse_finite_float(value: str) -> float:
    parsed = float(value)
    if not math.isfinite(parsed):
        raise RequestJSONError("non-finite JSON number is not allowed")
    return parsed


def _parse_integer(value: str) -> int:
    try:
        return int(value)
    except ValueError as exc:
        raise RequestJSONError("JSON integer is outside the supported parser range") from exc


def _precheck_json_depth(text: str) -> None:
    depth = 0
    in_string = False
    escaped = False
    for char in text:
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
        elif char == '"':
            in_string = True
        elif char in "[{":
            depth += 1
            if depth > MAX_JSON_DEPTH:
                raise RequestJSONError("request JSON nesting limit exceeded")
        elif char in "]}":
            depth -= 1


def _validate_json_shape(value: object, *, depth: int = 1) -> None:
    if depth > MAX_JSON_DEPTH:
        raise RequestJSONError("request JSON nesting limit exceeded")
    if isinstance(value, dict):
        if len(value) > MAX_OBJECT_MEMBERS:
            raise RequestJSONError("request JSON object member limit exceeded")
        for key, child in value.items():
            try:
                key_length = len(key.encode("utf-8", errors="strict"))
            except UnicodeEncodeError as exc:
                raise RequestJSONError("request JSON field name is not valid UTF-8") from exc
            if key_length > MAX_API_STRING_BYTES:
                raise RequestJSONError("request JSON field name exceeds the string limit")
            _validate_json_shape(child, depth=depth + 1)
    elif isinstance(value, list):
        if len(value) > MAX_ARRAY_ITEMS:
            raise RequestJSONError("request JSON array item limit exceeded")
        for child in value:
            _validate_json_shape(child, depth=depth + 1)
    elif isinstance(value, str):
        try:
            length = len(value.encode("utf-8", errors="strict"))
        except UnicodeEncodeError as exc:
            raise RequestJSONError("request JSON string is not valid UTF-8") from exc
        if length > MAX_API_STRING_BYTES:
            raise RequestJSONError("request JSON string exceeds the string limit")


def parse_submission_json(raw: bytes | str) -> SubmissionRequest:
    """Decode and validate the submission at the JSON boundary, rejecting duplicate keys."""
    if isinstance(raw, bytes):
        if len(raw) > MAX_SUBMISSION_BYTES:
            raise RequestJSONError("submission body exceeds 65,536 bytes")
        try:
            text = raw.decode("utf-8", errors="strict")
        except UnicodeDecodeError as exc:
            raise RequestJSONError("request body must be UTF-8 JSON") from exc
    elif isinstance(raw, str):
        text = raw
        try:
            if len(text.encode("utf-8", errors="strict")) > MAX_SUBMISSION_BYTES:
                raise RequestJSONError("submission body exceeds 65,536 bytes")
        except UnicodeEncodeError as exc:
            raise RequestJSONError("request body must be valid UTF-8 JSON") from exc
    else:
        raise TypeError("request body must be bytes or str")
    try:
        _precheck_json_depth(text)
        payload = json.loads(
            text,
            object_pairs_hook=_reject_duplicate_pairs,
            parse_constant=_reject_non_json_constant,
            parse_float=_parse_finite_float,
            parse_int=_parse_integer,
        )
    except DuplicateJSONFieldError:
        raise
    except RequestJSONError:
        raise
    except (json.JSONDecodeError, UnicodeEncodeError, RecursionError, ValueError) as exc:
        raise RequestJSONError("request body is not valid UTF-8 JSON") from exc
    if not isinstance(payload, dict):
        raise RequestJSONError("submission body must be a JSON object")
    _validate_json_shape(payload)
    return SubmissionRequest.model_validate(payload)


class TaskStatus(StrictModel):
    task_id: CanonicalUUID
    task_status: Literal[
        "submitted", "queued", "running", "outcome_unknown", "succeeded", "failed", "cancelled"
    ]
    execution_status: (
        Literal[
            "created", "planning", "running", "outcome_unknown", "succeeded", "failed", "cancelled"
        ]
        | None
    )
    result_status: Literal["not_ready", "available", "unavailable", "expired", "withheld"]
    result_verification: Literal[
        "not_evaluated", "verified", "rejected", "inconclusive", "not_applicable"
    ]
    effect_verification: Literal["not_applicable", "unverified", "verified", "rejected"]
    created_at: StrictStr
    updated_at: StrictStr
    terminal_at: StrictStr | None


class SubmissionAccepted(StrictModel):
    task_id: CanonicalUUID
    task_status: Literal[
        "submitted", "queued", "running", "outcome_unknown", "succeeded", "failed", "cancelled"
    ]
    status_url: StrictStr
    result_url: StrictStr
    created_at: StrictStr


class EvidenceRef(StrictModel):
    resource_id: CanonicalUUID
    version_id: CanonicalUUID
    content_sha256: StrictStr
    start_byte: StrictInt = Field(ge=0)
    end_byte: StrictInt = Field(gt=0)

    @field_validator("content_sha256")
    @classmethod
    def valid_digest(cls, value: str) -> str:
        if not re.fullmatch(r"[0-9a-f]{64}", value):
            raise ValueError("content_sha256 must be lowercase SHA-256 hex")
        return value

    @model_validator(mode="after")
    def nonempty_range(self) -> EvidenceRef:
        if self.end_byte <= self.start_byte:
            raise ValueError("evidence range must be nonempty")
        return self


class DocumentAnalysisResult(StrictModel):
    answer: StrictStr
    evidence: FrozenArray[EvidenceRef]


class SummarizationResult(StrictModel):
    summary: StrictStr
    evidence: FrozenArray[EvidenceRef]


class ExtractionFieldResult(StrictModel):
    name: StrictStr
    status: Literal["found", "not_found", "ambiguous"]
    value: StrictStr | StrictInt | StrictFloat | StrictBool | None
    evidence: FrozenArray[EvidenceRef]

    @field_validator("value")
    @classmethod
    def finite_number(cls, value: object) -> object:
        if isinstance(value, float) and not math.isfinite(value):
            raise ValueError("extraction number must be finite")
        return value


class StructuredExtractionResult(StrictModel):
    fields: FrozenArray[ExtractionFieldResult]


class ReasoningResult(StrictModel):
    answer: StrictStr
    evidence: FrozenArray[EvidenceRef]


class SourceCodeFinding(StrictModel):
    path: RepositoryPath
    start_line: StrictInt = Field(gt=0)
    end_line: StrictInt = Field(gt=0)
    severity: Literal["info", "low", "medium", "high"]
    summary: StrictStr
    evidence: StrictStr

    @model_validator(mode="after")
    def ordered_lines(self) -> SourceCodeFinding:
        if self.end_line < self.start_line:
            raise ValueError("end_line must be greater than or equal to start_line")
        return self


class SourceCodeAnalysisResult(StrictModel):
    findings: FrozenArray[SourceCodeFinding]


_RESULT_ADAPTERS: dict[str, TypeAdapter[BaseModel]] = {
    "document_analysis": TypeAdapter(DocumentAnalysisResult),
    "summarization": TypeAdapter(SummarizationResult),
    "structured_extraction": TypeAdapter(StructuredExtractionResult),
    "reasoning": TypeAdapter(ReasoningResult),
    "source_code_analysis": TypeAdapter(SourceCodeAnalysisResult),
}


def validate_task_result(task_type: TaskType, value: object) -> BaseModel:
    """Validate a result against the closed result schema for its task type."""
    adapter = _RESULT_ADAPTERS[task_type]
    return adapter.validate_python(value)
