"""Pydantic models matching the schemas in openapi.yaml."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

ChecklistCode = Literal["consort-2010", "consort-2025"]
CheckStatus = Literal["queued", "parsing", "checking", "done", "error"]
ItemStatus = Literal["reported", "possible", "not_found", "na"]
UserOverride = Literal["na", "reported"] | None
ExportFormat = Literal["docx", "pdf"]
DocumentSectionKind = Literal[
    "title", "abstract", "introduction", "methods", "results", "discussion", "declarations", "other"
]


class ErrorResponse(BaseModel):
    detail: str


# ---------- Checklists ----------


class ChecklistSummary(BaseModel):
    code: ChecklistCode
    name: str
    published_year: int


class ChecklistItem(BaseModel):
    id: str
    number: str
    text: str
    guidance: str
    allows_na: bool


class ChecklistSection(BaseModel):
    code: str
    title: str
    items: list[ChecklistItem]


class Checklist(BaseModel):
    code: ChecklistCode
    name: str
    sections: list[ChecklistSection]


# ---------- Documents ----------


class Paragraph(BaseModel):
    id: str
    text: str
    page: int | None
    start: int
    end: int
    subheading: str | None


class DocumentSection(BaseModel):
    id: str
    kind: DocumentSectionKind
    heading: str
    paragraphs: list[Paragraph]


class CheckDocument(BaseModel):
    title: str
    sections: list[DocumentSection]


# ---------- Checks ----------


class Evidence(BaseModel):
    paragraph_id: str
    start: int
    end: int
    quote: str


class ItemResult(BaseModel):
    item_id: str
    number: str
    section_code: str
    status: ItemStatus
    evidence: list[Evidence]
    rationale: str
    suggestion: str | None
    confidence: float = Field(ge=0, le=1)
    user_override: UserOverride
    user_location: str | None


class CheckSummary(BaseModel):
    reported: int = 0
    possible: int = 0
    not_found: int = 0
    na: int = 0
    total: int = 0


class Check(BaseModel):
    check_id: str
    checklist_code: ChecklistCode
    filename: str
    status: CheckStatus
    error: str | None
    created_at: datetime
    delete_after: datetime
    summary: CheckSummary | None
    results: list[ItemResult]


class CreateCheckResponse(BaseModel):
    check_id: str


class PatchItemRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # Both fields are required by the spec, but may be null.
    user_override: UserOverride = Field(...)
    user_location: str | None = Field(..., max_length=500)


# ---------- Auth ----------


class RegisterRequest(BaseModel):
    email: str = Field(min_length=3, max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    password: str = Field(min_length=8, max_length=128)
    name: str | None = Field(default=None, max_length=100)


class LoginRequest(BaseModel):
    email: str
    password: str


class User(BaseModel):
    id: str
    email: str
    name: str | None
    created_at: datetime


class TokenResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_at: datetime
    user: User


class CheckListEntry(BaseModel):
    check_id: str
    checklist_code: ChecklistCode
    filename: str
    status: CheckStatus
    created_at: datetime
    delete_after: datetime
