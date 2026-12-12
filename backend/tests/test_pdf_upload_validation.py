import asyncio
from io import BytesIO

import pytest
from fastapi import HTTPException, UploadFile

from app.main import read_pdf


def test_read_pdf_rejects_non_pdf_filename_before_reading():
    upload = UploadFile(filename="notes.txt", file=BytesIO(b"%PDF-1.4"))

    with pytest.raises(HTTPException) as raised:
        asyncio.run(read_pdf(upload))

    assert raised.value.status_code == 400
    assert raised.value.detail == "Please upload a PDF file"


def test_read_pdf_rejects_content_without_pdf_signature():
    upload = UploadFile(filename="document.pdf", file=BytesIO(b"not a PDF"))

    with pytest.raises(HTTPException) as raised:
        asyncio.run(read_pdf(upload))

    assert raised.value.status_code == 400
    assert raised.value.detail == "Invalid PDF file"
