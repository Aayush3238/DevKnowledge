"""Grounded answer structures and citation validation."""

from __future__ import annotations

from dataclasses import dataclass, field

from devknowledge.retrieval.types import Candidate


@dataclass
class Claim:
    kind: str  # source | inference | unknown
    text: str
    citations: list[dict[str, object]] = field(default_factory=list)

    def as_dict(self) -> dict[str, object]:
        return {"kind": self.kind, "text": self.text, "citations": self.citations}


@dataclass
class Answer:
    content: str
    claims: list[Claim]
    citations: list[dict[str, object]]
    token_usage: dict[str, object]

    def as_dict(self) -> dict[str, object]:
        return {
            "content": self.content,
            "claims": [claim.as_dict() for claim in self.claims],
            "citations": self.citations,
            "token_usage": self.token_usage,
        }


def validate_answer(answer: Answer, candidates: list[Candidate]) -> Answer:
    """Downgrade any citation that is not backed by retrieved context."""
    allowed = {str(candidate.chunk_id): candidate for candidate in candidates}
    validated: list[Claim] = []
    for claim in answer.claims:
        if claim.kind == "source":
            good = []
            for citation in claim.citations:
                chunk_id = str(citation.get("chunk_id", ""))
                candidate = allowed.get(chunk_id)
                if candidate is None:
                    continue
                if citation.get("path") != candidate.path:
                    continue
                if citation.get("start_line") != candidate.start_line:
                    continue
                good.append(citation)
            if good:
                claim.citations = good
                validated.append(claim)
                continue
            claim.citations = []
            claim.kind = "unknown"
        validated.append(claim)

    citations = [citation for claim in validated for citation in claim.citations]

    if not validated:
        validated = [
            Claim(
                kind="unknown",
                text="I could not verify an answer from the indexed source code.",
            )
        ]
    content = "\n\n".join(claim.text for claim in validated)
    return Answer(content=content, claims=validated, citations=citations, token_usage=answer.token_usage)
