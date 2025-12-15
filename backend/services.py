import difflib
import json
import re
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from openai import OpenAI, OpenAIError
from pypdf import PdfReader
from docx import Document as DocxDocument
from sqlalchemy.orm import Session

from . import models, settings


def read_text_from_file(path: Path) -> str:
    suffix = path.suffix.lower()
    if suffix == ".docx":
        return _read_docx(path)
    if suffix == ".pdf":
        return _read_pdf(path)
    return path.read_text(encoding="utf-8")


def _read_docx(path: Path) -> str:
    doc = DocxDocument(path)
    return "\n".join(p.text for p in doc.paragraphs)


def _read_pdf(path: Path) -> str:
    reader = PdfReader(str(path))
    parts = []
    for page in reader.pages:
        page_text = page.extract_text()
        if page_text:
            parts.append(page_text)
    return "\n".join(parts)


def extract_placeholders(text: str) -> List[str]:
    return sorted(set(re.findall(r"\[[^\]]+\]", text)))


def extract_metadata(text: str) -> Dict[str, str]:
    amounts = re.findall(r"\$[\d,.]+", text)
    dates = re.findall(r"\b\d{1,2}/\d{1,2}/\d{2,4}\b", text)
    lien_match = re.search(r"lien\s+position[:\-]?\s*(\w+)", text, re.IGNORECASE)
    venue_match = re.search(r"(?:venue|governing law)[:\-]?\s*([A-Za-z ]+)", text, re.IGNORECASE)

    metadata: Dict[str, str] = {}
    if amounts:
        metadata["amounts"] = ", ".join(amounts[:3])
    if dates:
        metadata["dates"] = ", ".join(dates[:3])
    if lien_match:
        metadata["lien_position"] = lien_match.group(1)
    if venue_match:
        metadata["jurisdiction"] = venue_match.group(1)
    placeholders = extract_placeholders(text)
    if placeholders:
        metadata["placeholders"] = ", ".join(placeholders)
    return metadata


def build_improvement_prompt(original: str, settings_payload: dict, allow_economic_changes: bool) -> str:
    tone = settings_payload.get("tone", "crisp")
    posture = settings_payload.get("risk_posture", "balanced")
    jurisdiction = settings_payload.get("jurisdiction") or "unspecified"
    clauses = ", ".join(settings_payload.get("clause_toggles") or ["default protections"])

    instructions = [
        "You are a high-stakes deal editor for lender-facing documents.",
        "Preserve economics unless explicitly allowed; avoid inventing facts.",
        f"Tone: {tone}; risk posture: {posture}; jurisdiction: {jurisdiction}.",
        "Detect ambiguities, missing data, contradictions, and placeholders.",
        f"Clause toggles enabled: {clauses}.",
        "Return JSON with keys: improved_text, issues, questions, exhibits, upgrades.",
        "Issues are short bullet strings with severity. Questions should be minimal and targeted.",
        "Exhibits: recommend relevant supporting documents. Upgrades: lender protections to optionally add.",
    ]
    if not allow_economic_changes:
        instructions.append("Do not change principal, rates, fees, or economics unless clarifying phrasing.")
    prompt = "\\n".join(instructions) + f"\\n\\nDocument:\\n{original}"
    return prompt


def call_model(prompt: str, settings_payload: dict) -> Tuple[str, List[str], List[str], List[str], List[str]]:
    client = None
    if settings.OPENAI_API_KEY:
        client = OpenAI(api_key=settings.OPENAI_API_KEY)

    model_name = settings_payload.get("model") or settings.OPENAI_MODEL
    max_tokens = settings_payload.get("max_tokens") or settings.OPENAI_MAX_TOKENS

    fallback_response = {
        "improved_text": "[Improved draft]\\n" + prompt[:500],
        "issues": ["Example issue: Placeholder [Investor Name] still present."],
        "questions": ["Please confirm lien position and governing law."],
        "exhibits": ["Title commitment", "Insurance certificate"],
        "upgrades": ["Add default interest cure period", "Clarify late fee cap"],
    }

    if not client:
        return (
            fallback_response["improved_text"],
            fallback_response["issues"],
            fallback_response["questions"],
            fallback_response["exhibits"],
            fallback_response["upgrades"],
        )

    try:
        response = client.responses.create(
            model=model_name,
            messages=[
                {"role": "system", "content": "You are a precise lender-side document editor."},
                {"role": "user", "content": prompt},
            ],
            max_output_tokens=max_tokens,
            response_format={"type": "json_object"},
            temperature=0.2,
        )
        raw = response.output_parsed if hasattr(response, "output_parsed") else None
        data = raw or json.loads(response.output_text)
        return (
            data.get("improved_text", fallback_response["improved_text"]),
            data.get("issues", fallback_response["issues"]),
            data.get("questions", fallback_response["questions"]),
            data.get("exhibits", fallback_response["exhibits"]),
            data.get("upgrades", fallback_response["upgrades"]),
        )
    except OpenAIError:
        return (
            fallback_response["improved_text"],
            fallback_response["issues"],
            fallback_response["questions"],
            fallback_response["exhibits"],
            fallback_response["upgrades"],
        )


def make_diff(original: str, improved: str) -> str:
    original_lines = original.splitlines(keepends=True)
    improved_lines = improved.splitlines(keepends=True)
    diff = difflib.unified_diff(original_lines, improved_lines, fromfile="original", tofile="improved")
    return "".join(diff)


def next_revision_number(db: Session, document_id: int) -> int:
    count = (
        db.query(models.Revision)
        .filter(models.Revision.document_id == document_id)
        .count()
    )
    return count + 1


def create_revision(
    db: Session,
    document: models.Document,
    improved_text: str,
    diff_text: str,
    issues: List[str],
    questions: List[str],
    exhibits: List[str],
    upgrades: List[str],
    run_settings: dict,
) -> models.Revision:
    revision = models.Revision(
        document_id=document.id,
        revision_number=next_revision_number(db, document.id),
        improved_text=improved_text,
        diff_text=diff_text,
        issues=issues,
        questions=questions,
        exhibits=exhibits,
        upgrades=upgrades,
        run_settings=run_settings,
    )
    db.add(revision)
    db.commit()
    db.refresh(revision)
    return revision


def validation_warnings(text: str) -> List[str]:
    warnings = []
    placeholders = extract_placeholders(text)
    if placeholders:
        warnings.append(f"Placeholders detected: {', '.join(placeholders)}")
    if "lien" not in text.lower():
        warnings.append("Missing explicit lien position reference.")
    if "governing law" not in text.lower():
        warnings.append("Missing governing law / venue language.")
    return warnings


def export_package(deal: models.Deal, documents: List[models.Document], output_dir: Path) -> Path:
    timestamp = datetime.utcnow().strftime("%Y%m%d-%H%M%S")
    package_dir = output_dir / f"{deal.deal_name.replace(' ', '_')}-lender-package-{timestamp}"
    package_dir.mkdir(parents=True, exist_ok=True)

    for doc in documents:
        latest_revision = doc.revisions[-1] if doc.revisions else None
        body = latest_revision.improved_text if latest_revision else doc.original_text
        (package_dir / f"{doc.type}.txt").write_text(body, encoding="utf-8")
        if latest_revision:
            (package_dir / f"{doc.type}-diff.txt").write_text(latest_revision.diff_text, encoding="utf-8")

    return package_dir
