from datetime import datetime
from typing import Optional

from sqlalchemy import JSON, Column, DateTime, ForeignKey, Integer, String, Text, Boolean
from sqlalchemy.orm import relationship

from .db import Base


class Deal(Base):
    __tablename__ = "deals"

    id = Column(Integer, primary_key=True, index=True)
    deal_name = Column(String, nullable=False)
    property_address = Column(String, nullable=True)
    jurisdiction = Column(String, nullable=True)
    sponsor_entity = Column(String, nullable=True)
    borrower_entity = Column(String, nullable=True)
    guarantor = Column(String, nullable=True)
    principal = Column(String, nullable=True)
    return_terms = Column(String, nullable=True)
    term = Column(String, nullable=True)
    maturity_date = Column(String, nullable=True)
    lien_position = Column(String, nullable=True)
    status = Column(String, default="draft")
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    documents = relationship("Document", back_populates="deal", cascade="all, delete-orphan")


class Document(Base):
    __tablename__ = "documents"

    id = Column(Integer, primary_key=True, index=True)
    deal_id = Column(Integer, ForeignKey("deals.id"), nullable=True)
    type = Column(String, nullable=False, default="other")
    source_format = Column(String, nullable=True)
    original_text = Column(Text, nullable=False)
    metadata_snapshot = Column(JSON, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    deal = relationship("Deal", back_populates="documents")
    revisions = relationship("Revision", back_populates="document", cascade="all, delete-orphan")


class Revision(Base):
    __tablename__ = "revisions"

    id = Column(Integer, primary_key=True, index=True)
    document_id = Column(Integer, ForeignKey("documents.id"), nullable=False)
    revision_number = Column(Integer, nullable=False, default=1)
    improved_text = Column(Text, nullable=False)
    diff_text = Column(Text, nullable=False)
    issues = Column(JSON, nullable=True)
    questions = Column(JSON, nullable=True)
    exhibits = Column(JSON, nullable=True)
    upgrades = Column(JSON, nullable=True)
    run_settings = Column(JSON, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    approved_by = Column(String, nullable=True)
    approved_at = Column(DateTime, nullable=True)

    document = relationship("Document", back_populates="revisions")


class ClauseLibraryItem(Base):
    __tablename__ = "clauses"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False)
    category = Column(String, nullable=True)
    clause_text = Column(Text, nullable=False)
    jurisdiction_tags = Column(String, nullable=True)
    aggressiveness_level = Column(String, nullable=True)
    enabled_by_default = Column(Boolean, default=False)


class ChecklistItem(Base):
    __tablename__ = "checklist_items"

    id = Column(Integer, primary_key=True, index=True)
    deal_id = Column(Integer, ForeignKey("deals.id"), nullable=False)
    item_name = Column(String, nullable=False)
    status = Column(String, default="pending")
    notes = Column(Text, nullable=True)
    attachment = Column(String, nullable=True)

    deal = relationship("Deal", backref="checklist_items")
