from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, Field


class DealCreate(BaseModel):
    deal_name: str
    property_address: Optional[str] = None
    jurisdiction: Optional[str] = None
    sponsor_entity: Optional[str] = None
    borrower_entity: Optional[str] = None
    guarantor: Optional[str] = None
    principal: Optional[str] = None
    return_terms: Optional[str] = None
    term: Optional[str] = None
    maturity_date: Optional[str] = None
    lien_position: Optional[str] = None
    status: Optional[str] = "draft"


class DealResponse(DealCreate):
    id: int
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class DocumentCreate(BaseModel):
    deal_id: Optional[int] = None
    type: str = "other"
    source_format: str = "paste"
    original_text: str
    metadata_snapshot: Optional[dict] = None


class DocumentResponse(DocumentCreate):
    id: int
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class RunSettings(BaseModel):
    model: Optional[str] = None
    max_tokens: Optional[int] = None
    tone: Optional[str] = "crisp"
    risk_posture: Optional[str] = "balanced"
    jurisdiction: Optional[str] = None
    enable_upgrades: bool = False
    clause_toggles: Optional[List[str]] = None


class ImproveRequest(BaseModel):
    document_id: int
    allow_economic_changes: bool = False
    settings: RunSettings = Field(default_factory=RunSettings)


class RevisionResponse(BaseModel):
    id: int
    revision_number: int
    improved_text: str
    diff_text: str
    issues: Optional[list] = None
    questions: Optional[list] = None
    exhibits: Optional[list] = None
    upgrades: Optional[list] = None
    run_settings: Optional[dict] = None
    created_at: datetime

    class Config:
        from_attributes = True
