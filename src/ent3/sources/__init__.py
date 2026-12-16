"""Provider-neutral immutable source contracts and synthetic adapters."""

from ent3.sources.contracts import SourceResolver
from ent3.sources.models import (
    ACLDecision,
    ACLValidityEvidence,
    DocumentSourceRef,
    GitObjectFormat,
    GitObjectId,
    RepositoryFileRef,
    RepositorySourceRef,
    SourceAvailability,
    VerifiedSourceContent,
)

__all__ = [
    "ACLDecision",
    "ACLValidityEvidence",
    "DocumentSourceRef",
    "GitObjectFormat",
    "GitObjectId",
    "RepositoryFileRef",
    "RepositorySourceRef",
    "SourceAvailability",
    "SourceResolver",
    "VerifiedSourceContent",
]
