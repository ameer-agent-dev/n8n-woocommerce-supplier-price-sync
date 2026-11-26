import base64
import hashlib
import io
import re
import subprocess
from typing import Any

import pdfplumber
import pytesseract
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from pdf2image import convert_from_bytes
from PIL import Image
from pydantic import BaseModel

app = FastAPI(title="Shared Doc-Parser (pdfplumber + Tesseract)", version="1.0.0")


class Base64ParseRequest(BaseModel):
    filename: str = "document.pdf"
    content_base64: str
    ocr_fallback: bool = True


def _extract_deterministic_fields(text: str) -> dict[str, Any]:
    po_matches = sorted(set(re.findall(r"\bPO[-#]?\d+(?:-[a-zA-Z0-9]+)?\b", text, flags=re.IGNORECASE)))
    inv_matches = sorted(set(re.findall(r"\bINV[-#]?\d+(?:-[a-zA-Z0-9]+)?\b", text, flags=re.IGNORECASE)))
    date_matches = sorted(set(re.findall(r"\b\d{4}-\d{2}-\d{2}\b", text)))
    amount_matches = re.findall(r"(?:USD|EUR|GBP|\$|€|£)\s*([0-9][0-9,]*(?:\.\d{2})?)", text)
    return {
        "po_numbers": po_matches,
        "invoice_numbers": inv_matches,
        "dates": date_matches,
        "amounts": [a.replace(",", "") for a in amount_matches],
    }


def _parse_bytes(filename: str, raw: bytes, ocr_fallback: bool = True) -> dict[str, Any]:
    if not raw:
        raise HTTPException(status_code=422, detail="Empty file payload")

    digest = hashlib.sha256(raw).hexdigest()
    lower = filename.lower()

    if lower.endswith((".txt", ".csv", ".xml", ".json")):
        text = raw.decode("utf-8", errors="replace")
        return {
            "filename": filename,
            "sha256": digest,
            "size_bytes": len(raw),
            "page_count": 1,
            "method": "plain_text",
            "text": text,
            "pages": [{"page": 1, "text": text, "tables": []}],
            "tables": [],
            "extracted_fields": _extract_deterministic_fields(text),
        }

    if lower.endswith((".png", ".jpg", ".jpeg", ".tiff", ".bmp", ".webp")):
        try:
            img = Image.open(io.BytesIO(raw))
            text = pytesseract.image_to_string(img)
        except Exception as exc:
            raise HTTPException(status_code=422, detail=f"Image OCR failed: {exc}") from exc
        return {
            "filename": filename,
            "sha256": digest,
            "size_bytes": len(raw),
            "page_count": 1,
            "method": "tesseract_ocr",
            "text": text.strip(),
            "pages": [{"page": 1, "text": text.strip(), "tables": []}],
            "tables": [],
            "extracted_fields": _extract_deterministic_fields(text),
        }

    # Default: PDF via pdfplumber with optional Tesseract OCR fallback
    pages_out: list[dict[str, Any]] = []
    all_tables: list[list[list[str | None]]] = []
    all_text_parts: list[str] = []
    method = "pdfplumber"

    try:
        with pdfplumber.open(io.BytesIO(raw)) as pdf:
            page_count = len(pdf.pages)
            for idx, page in enumerate(pdf.pages, start=1):
                page_text = (page.extract_text() or "").strip()
                page_tables = page.extract_tables() or []
                pages_out.append({"page": idx, "text": page_text, "tables": page_tables})
                all_tables.extend(page_tables)
                if page_text:
                    all_text_parts.append(page_text)
    except Exception as exc:
        raise HTTPException(status_code=422, detail=f"Corrupted or unreadable PDF: {exc}") from exc

    combined_text = "\n\n".join(all_text_parts).strip()

    if not combined_text and ocr_fallback:
        try:
            images = convert_from_bytes(raw)
            ocr_pages: list[dict[str, Any]] = []
            ocr_parts: list[str] = []
            for idx, img in enumerate(images, start=1):
                txt = pytesseract.image_to_string(img).strip()
                ocr_pages.append({"page": idx, "text": txt, "tables": []})
                if txt:
                    ocr_parts.append(txt)
            pages_out = ocr_pages
            combined_text = "\n\n".join(ocr_parts).strip()
            method = "tesseract_ocr"
            page_count = len(images)
        except Exception as exc:
            raise HTTPException(status_code=422, detail=f"PDF OCR fallback failed: {exc}") from exc

    return {
        "filename": filename,
        "sha256": digest,
        "size_bytes": len(raw),
        "page_count": page_count,
        "method": method,
        "text": combined_text,
        "pages": pages_out,
        "tables": all_tables,
        "extracted_fields": _extract_deterministic_fields(combined_text),
    }


@app.get("/health")
def health() -> dict[str, Any]:
    tess_ver = subprocess.check_output(["tesseract", "--version"], text=True).splitlines()[0]
    return {
        "status": "ok",
        "service": "doc-parser",
        "pdfplumber": pdfplumber.__version__,
        "tesseract": tess_ver,
    }


@app.post("/parse")
async def parse_upload(
    file: UploadFile = File(...),
    ocr_fallback: bool = Form(True),
) -> dict[str, Any]:
    raw = await file.read()
    return _parse_bytes(file.filename or "upload.pdf", raw, ocr_fallback=ocr_fallback)


@app.post("/parse/base64")
def parse_base64(payload: Base64ParseRequest) -> dict[str, Any]:
    try:
        raw = base64.b64decode(payload.content_base64, validate=True)
    except Exception as exc:
        raise HTTPException(status_code=422, detail=f"Invalid base64 payload: {exc}") from exc
    return _parse_bytes(payload.filename, raw, ocr_fallback=payload.ocr_fallback)
