from __future__ import annotations

from typing import Any, Literal, Optional

from pydantic import BaseModel, Field


class Clause(BaseModel):
    id: str                      # "C0" is the preamble
    number: Optional[str] = None
    heading: str
    text: str
    start: int                   # character offsets into the full contract text
    end: int
    types: list[str] = Field(default_factory=list)


class Evidence(BaseModel):
    """Where a value came from: an exact substring of one clause."""
    clause_id: str
    quote: str


class Term(BaseModel):
    name: str
    value: Any
    evidence: Optional[Evidence] = None


class RiskFinding(BaseModel):
    rule: str
    severity: Literal["high", "medium", "low"]
    title: str
    explanation: str
    evidence: Optional[Evidence] = None


class ContractAnalysis(BaseModel):
    title: str
    clauses: list[Clause]
    terms: dict[str, Term]
    risks: list[RiskFinding]


class SearchHit(BaseModel):
    contract_id: Optional[str] = None
    clause_id: str
    heading: str
    score: float
    snippet: str


class Answer(BaseModel):
    answer: str
    citations: list[Evidence]
    mode: Literal["extractive", "llm"]
    grounded: bool
