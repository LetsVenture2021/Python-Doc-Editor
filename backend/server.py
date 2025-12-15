from pathlib import Path
from typing import List

from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session

from . import db, models, schemas, services, settings

app = FastAPI(title="Investor Document Perfection Studio", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def get_db():
    database = db.SessionLocal()
    try:
        yield database
    finally:
        database.close()


@app.on_event("startup")
def startup_event():
    db.init_db()


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/deals", response_model=schemas.DealResponse)
def create_deal(payload: schemas.DealCreate, database: Session = Depends(get_db)):
    deal = models.Deal(**payload.dict())
    database.add(deal)
    database.commit()
    database.refresh(deal)
    return deal


@app.get("/deals", response_model=List[schemas.DealResponse])
def list_deals(database: Session = Depends(get_db)):
    return database.query(models.Deal).order_by(models.Deal.created_at.desc()).all()


@app.post("/documents", response_model=schemas.DocumentResponse)
def create_document(payload: schemas.DocumentCreate, database: Session = Depends(get_db)):
    data = payload.dict()
    if not data.get("metadata_snapshot"):
        data["metadata_snapshot"] = services.extract_metadata(payload.original_text)
    doc = models.Document(**data)
    database.add(doc)
    database.commit()
    database.refresh(doc)
    return doc


@app.get("/deals/{deal_id}/documents", response_model=List[schemas.DocumentResponse])
def list_documents(deal_id: int, database: Session = Depends(get_db)):
    docs = (
        database.query(models.Document)
        .filter(models.Document.deal_id == deal_id)
        .order_by(models.Document.created_at.desc())
        .all()
    )
    return docs


@app.get("/documents/{document_id}", response_model=schemas.DocumentResponse)
def get_document(document_id: int, database: Session = Depends(get_db)):
    doc = database.get(models.Document, document_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    return doc


@app.get("/documents/{document_id}/revisions", response_model=List[schemas.RevisionResponse])
def get_revisions(document_id: int, database: Session = Depends(get_db)):
    doc = database.get(models.Document, document_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    return doc.revisions


@app.post("/improve", response_model=schemas.RevisionResponse)
def improve_document(request: schemas.ImproveRequest, database: Session = Depends(get_db)):
    doc = database.get(models.Document, request.document_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")

    run_settings = request.settings.dict()
    prompt = services.build_improvement_prompt(doc.original_text, run_settings, request.allow_economic_changes)
    improved_text, issues, questions, exhibits, upgrades = services.call_model(prompt, run_settings)
    diff = services.make_diff(doc.original_text, improved_text)
    revision = services.create_revision(
        database,
        doc,
        improved_text=improved_text,
        diff_text=diff,
        issues=issues,
        questions=questions,
        exhibits=exhibits,
        upgrades=upgrades,
        run_settings=run_settings,
    )
    doc.metadata_snapshot = doc.metadata_snapshot or services.extract_metadata(doc.original_text)
    database.add(doc)
    database.commit()
    database.refresh(revision)
    return revision


@app.post("/export/{deal_id}")
def export_package(deal_id: int, database: Session = Depends(get_db)):
    deal = database.get(models.Deal, deal_id)
    if not deal:
        raise HTTPException(status_code=404, detail="Deal not found")
    docs = database.query(models.Document).filter(models.Document.deal_id == deal_id).all()
    if not docs:
        raise HTTPException(status_code=400, detail="No documents to export")
    package_path = services.export_package(deal, docs, settings.DATA_DIR)
    return {"package_path": str(package_path)}


def run():
    import uvicorn

    uvicorn.run("backend.server:app", host="127.0.0.1", port=8000, reload=False)


if __name__ == "__main__":
    run()
