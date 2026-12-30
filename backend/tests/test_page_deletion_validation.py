import fitz
import pytest

from app.pdf_service import redact_page, remove_pages, replace_text_span, rotate_page


def _two_page_pdf() -> bytes:
    document = fitz.open()
    document.new_page()
    document.new_page()
    data = document.tobytes()
    document.close()
    return data


def test_remove_pages_rejects_out_of_range_indexes():
    with pytest.raises(ValueError, match="Page index out of range"):
        remove_pages(_two_page_pdf(), [2])


def test_remove_pages_deduplicates_valid_indexes():
    output = remove_pages(_two_page_pdf(), [1, 1])
    document = fitz.open(stream=output, filetype="pdf")

    try:
        assert len(document) == 1
    finally:
        document.close()


def test_remove_pages_rejects_deleting_every_page():
    with pytest.raises(ValueError, match="retain at least one page"):
        remove_pages(_two_page_pdf(), [0, 1])


def test_remove_pages_rejects_all_pages_even_when_indexes_repeat():
    with pytest.raises(ValueError, match="retain at least one page"):
        remove_pages(_two_page_pdf(), [0, 1, 1])


@pytest.mark.parametrize("page_index", [True, False, 0.5, 1.0, "0"])
def test_remove_pages_rejects_non_integer_indexes(page_index):
    with pytest.raises(ValueError, match="Page index must be an integer"):
        remove_pages(_two_page_pdf(), [page_index])


@pytest.mark.parametrize("operation", [rotate_page, redact_page])
@pytest.mark.parametrize("page_index", [True, False, 0.5, 1.0, "0"])
def test_page_operations_reject_non_integer_indexes(operation, page_index):
    arguments = (page_index, 90) if operation is rotate_page else (page_index, [])
    with pytest.raises(ValueError, match="Page index must be an integer"):
        operation(_two_page_pdf(), *arguments)


@pytest.mark.parametrize("page_index", [True, False, 0.5, 1.0, "0"])
def test_text_replacement_rejects_non_integer_page_indexes(page_index):
    with pytest.raises(ValueError, match="Page index must be an integer"):
        replace_text_span(_two_page_pdf(), page_index, [0, 0, 10, 10], "replacement")
