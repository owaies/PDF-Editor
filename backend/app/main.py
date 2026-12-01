import json
import logging

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response
from pydantic import BaseModel, Field, ValidationError, field_validator
import math
from .pdf_service import extract_text_spans, remove_pages, rotate_page, redact_page, replace_text_span
from .text_replace import replace_text_spans

app = FastAPI(title="PDF Editor API", version="0.4.0")
logger = logging.getLogger(__name__)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Content-Type"],
)

class PageRotation(BaseModel):
    pageIndex: int = Field(ge=0)
    delta: int = Field(default=90, ge=-360, le=360, multiple_of=90)

class RedactionRequest(BaseModel):
    pageIndex: int = Field(ge=0)
    rects: list[list[float]] = Field(min_length=1, max_length=200)

    @field_validator("rects")
    @classmethod
    def validate_rects(cls, value):
        if any(len(rect) != 4 for rect in value):
            raise ValueError("Each redaction rectangle must contain exactly four coordinates")
        if any(not all(math.isfinite(float(coord)) for coord in rect) for rect in value):
            raise ValueError("Redaction coordinates must be finite numbers")
        if any(rect[2] <= rect[0] or rect[3] <= rect[1] for rect in value):
            raise ValueError("Each redaction rectangle must have positive width and height")
        return value

class DeletePagesRequest(BaseModel):
    pageIndexes: list[int] = Field(min_length=1, max_length=200)

    @field_validator("pageIndexes")
    @classmethod
    def validate_page_indexes(cls, value):
        if any(index < 0 for index in value):
            raise ValueError("Page indexes must be non-negative")
        return value

class TextReplacementRequest(BaseModel):
    pageIndex: int = Field(ge=0)
    bbox: list[float] = Field(min_length=4, max_length=4)
    text: str = Field(max_length=5000)
    font: str = Field(default="", max_length=200)
    size: float = Field(default=11, gt=0, le=200)
    color: int = Field(default=0, ge=0, le=0xFFFFFF)

    @field_validator("bbox")
    @classmethod
    def validate_bbox(cls, value):
        if not all(math.isfinite(float(coord)) for coord in value):
            raise ValueError("Text replacement coordinates must be finite numbers")
        if value[2] <= value[0] or value[3] <= value[1]:
            raise ValueError("Text replacement rectangle must have positive width and height")
        return value

class TextReplacementEdit(BaseModel):
    pageIndex: int = Field(ge=0)
    sourceBBox: list[float] = Field(min_length=4, max_length=4)
    targetBBox: list[float] | None = Field(default=None, min_length=4, max_length=4)
    text: str = Field(default="", max_length=5000)
    font: str = Field(default="", max_length=200)
    size: float = Field(default=11, gt=0, le=200)
    color: int = Field(default=0, ge=0, le=0xFFFFFF)

    @field_validator("sourceBBox", "targetBBox")
    @classmethod
    def validate_bbox(cls, value):
        if value is not None and not all(math.isfinite(float(coord)) for coord in value):
            raise ValueError("Text replacement coordinates must be finite numbers")
        if value is not None and (value[2] <= value[0] or value[3] <= value[1]):
            raise ValueError("Text replacement rectangle must have positive width and height")
        return value

class BatchTextReplacementRequest(BaseModel):
    edits: list[TextReplacementEdit] = Field(min_length=1, max_length=200)

@app.get("/api/health")
def health():
    return {"status": "ok", "service": "pdf-editor", "version": "0.4.0"}

async def read_pdf(file: UploadFile) -> bytes:
    if not file.filename or not file.filename.lower().endswith(".pdf"):
        raise HTTPException(400, "Please upload a PDF file")
    # Read at most one byte beyond the limit so oversized files are rejected
    # without materializing the entire upload in application memory.
    max_bytes = 100 * 1024 * 1024
    data = await file.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise HTTPException(413, "PDF is larger than the 100 MB local editing limit")
    if not data.startswith(b"%PDF"):
        raise HTTPException(400, "Invalid PDF file")
    return data

def parse_request(raw: str, model: type[BaseModel]) -> BaseModel:
    try:
        return model.model_validate(json.loads(raw))
    except (json.JSONDecodeError, ValidationError):
        # Validation exceptions can include submitted field values. Keep the
        # client response generic so document text and other inputs are not echoed.
        raise HTTPException(400, "Invalid request payload.") from None

@app.post("/api/pdf/text-spans")
async def text_spans(file: UploadFile = File(...)):
    data = await read_pdf(file)
    try:
        return {"spans": extract_text_spans(data)}
    except Exception:
        logger.exception("PDF text extraction failed")
        raise HTTPException(422, "Could not inspect PDF text.") from None

@app.post("/api/pdf/delete-pages")
async def delete_pages(request: str = Form(...), file: UploadFile = File(...)):
    data = await read_pdf(file)
    parsed = parse_request(request, DeletePagesRequest)
    try:
        out = remove_pages(data, parsed.pageIndexes)
        return Response(out, media_type="application/pdf")
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except Exception:
        logger.exception("PDF page deletion failed")
        raise HTTPException(422, "Could not delete PDF pages.") from None

@app.post("/api/pdf/rotate-page")
async def rotate(request: str = Form(...), file: UploadFile = File(...)):
    data = await read_pdf(file)
    parsed = parse_request(request, PageRotation)
    try:
        out = rotate_page(data, parsed.pageIndex, parsed.delta)
        return Response(out, media_type="application/pdf")
    except Exception:
        logger.exception("PDF page rotation failed")
        raise HTTPException(422, "Could not rotate the PDF page.") from None

@app.post("/api/pdf/redact")
async def redact(request: str = Form(...), file: UploadFile = File(...)):
    data = await read_pdf(file)
    parsed = parse_request(request, RedactionRequest)
    try:
        out = redact_page(data, parsed.pageIndex, parsed.rects)
        return Response(out, media_type="application/pdf")
    except Exception:
        logger.exception("PDF redaction failed")
        raise HTTPException(422, "Could not apply PDF redaction.") from None

@app.post("/api/pdf/replace-text")
async def replace_text(request: str = Form(...), file: UploadFile = File(...)):
    data = await read_pdf(file)
    parsed = parse_request(request, TextReplacementRequest)
    try:
        out = replace_text_span(data, parsed.pageIndex, parsed.bbox, parsed.text, parsed.font, parsed.size, parsed.color)
        return Response(out, media_type="application/pdf")
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    except Exception:
        logger.exception("PDF text replacement failed")
        raise HTTPException(422, "Could not replace PDF text.") from None

@app.post("/api/pdf/replace-text-spans")
async def replace_text_batch(request: str = Form(...), file: UploadFile = File(...)):
    data = await read_pdf(file)
    parsed = parse_request(request, BatchTextReplacementRequest)
    try:
        edits = [edit.model_dump() for edit in parsed.edits]
        for edit in edits:
            if edit.get("targetBBox") is None:
                edit["targetBBox"] = edit["sourceBBox"]
        out = replace_text_spans(data, edits)
        return Response(out, media_type="application/pdf")
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    except Exception:
        logger.exception("PDF batch text replacement failed")
        raise HTTPException(422, "Could not replace PDF text spans.") from None
