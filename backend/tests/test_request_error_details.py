import pytest
from fastapi import HTTPException

from app.main import PageRotation, TextReplacementRequest, parse_request


def test_malformed_json_returns_generic_request_error():
    with pytest.raises(HTTPException) as raised:
        parse_request('{"pageIndex":', PageRotation)

    assert raised.value.status_code == 400
    assert raised.value.detail == "Invalid request payload."


def test_validation_error_does_not_echo_submitted_document_text():
    private_text = "CONFIDENTIAL_DOCUMENT_CONTENT"
    payload = {
        "pageIndex": 0,
        "bbox": [0, 0, 100, 20],
        "text": {"private": private_text},
    }

    with pytest.raises(HTTPException) as raised:
        parse_request(__import__("json").dumps(payload), TextReplacementRequest)

    assert raised.value.status_code == 400
    assert raised.value.detail == "Invalid request payload."
    assert private_text not in str(raised.value.detail)
    assert private_text not in str(raised.value)


def test_valid_request_still_parses_successfully():
    parsed = parse_request(
        '{"pageIndex":0,"delta":180}',
        PageRotation,
    )

    assert parsed.pageIndex == 0
    assert parsed.delta == 180
