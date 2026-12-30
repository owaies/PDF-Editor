import fitz


def open_pdf(data: bytes) -> fitz.Document:
    return fitz.open(stream=data, filetype="pdf")


def _validate_page_index(page_index: int, page_count: int) -> None:
    if isinstance(page_index, bool) or not isinstance(page_index, int):
        raise ValueError("Page index must be an integer")
    if not 0 <= page_index < page_count:
        raise ValueError("Page index out of range")


def extract_text_spans(data: bytes):
    doc = open_pdf(data)
    try:
        result = []
        for page_index, page in enumerate(doc):
            page_dict = page.get_text("dict")
            for block_index, block in enumerate(page_dict.get("blocks", [])):
                if block.get("type") != 0:
                    continue
                for line_index, line in enumerate(block.get("lines", [])):
                    for span_index, span in enumerate(line.get("spans", [])):
                        result.append({
                            "id": f"p{page_index}-b{block_index}-l{line_index}-s{span_index}",
                            "pageIndex": page_index,
                            "text": span.get("text", ""),
                            "bbox": list(span.get("bbox", (0, 0, 0, 0))),
                            "font": span.get("font", ""),
                            "size": span.get("size", 0),
                            "color": span.get("color", 0),
                            "flags": span.get("flags", 0),
                            "origin": list(span.get("origin", (0, 0))),
                        })
        return result
    finally:
        doc.close()


def remove_pages(data: bytes, page_indexes: list[int]) -> bytes:
    doc = open_pdf(data)
    try:
        for index in page_indexes:
            _validate_page_index(index, len(doc))

        valid = sorted(set(page_indexes), reverse=True)
        if len(valid) >= len(doc):
            raise ValueError("A PDF must retain at least one page")

        for index in valid:
            doc.delete_page(index)
        return doc.tobytes(garbage=4, deflate=True)
    finally:
        doc.close()


def rotate_page(data: bytes, page_index: int, delta: int) -> bytes:
    doc = open_pdf(data)
    try:
        _validate_page_index(page_index, len(doc))
        page = doc[page_index]
        page.set_rotation((page.rotation + delta) % 360)
        return doc.tobytes(garbage=4, deflate=True)
    finally:
        doc.close()


def redact_page(data: bytes, page_index: int, rects: list[list[float]]) -> bytes:
    doc = open_pdf(data)
    try:
        _validate_page_index(page_index, len(doc))
        page = doc[page_index]
        for coords in rects:
            if len(coords) != 4:
                continue
            page.add_redact_annot(fitz.Rect(*coords), fill=(1, 1, 1))
        page.apply_redactions()
        return doc.tobytes(garbage=4, deflate=True)
    finally:
        doc.close()


def _font_for_name(name: str) -> str:
    """Map common PDF font names to PyMuPDF built-ins when needed."""
    n = (name or "").lower()
    if "courier" in n or "mono" in n:
        return "cour"
    if "times" in n or "serif" in n or "roman" in n:
        return "tiro"
    return "helv"


def _rgb_from_int(value: int) -> tuple[float, float, float]:
    value = int(value) & 0xFFFFFF
    return ((value >> 16 & 255) / 255, (value >> 8 & 255) / 255, (value & 255) / 255)


def _insert_fitted_text(
    page: fitz.Page,
    rect: fitz.Rect,
    text: str,
    fontname: str,
    size: float,
    color: tuple[float, float, float],
) -> None:
    """Insert replacement text only when it fits inside the selected rectangle."""
    if not text:
        return

    font_size = max(1.0, float(size))
    minimum_size = min(5.0, font_size)
    while True:
        remaining = page.insert_textbox(
            rect,
            text,
            fontname=fontname,
            fontsize=font_size,
            color=color,
            align=fitz.TEXT_ALIGN_LEFT,
            overlay=True,
        )
        if remaining >= 0:
            return
        if font_size <= minimum_size:
            break
        font_size = max(minimum_size, font_size * 0.92)

    raise ValueError("Replacement text does not fit inside the selected PDF text box")


def replace_text_span(
    data: bytes,
    page_index: int,
    bbox: list[float],
    text: str,
    font: str = "",
    size: float = 11,
    color: int = 0,
) -> bytes:
    """Replace one text span while preserving unrelated page graphics/images."""
    if len(bbox) != 4:
        raise ValueError("bbox must contain four coordinates")
    doc = open_pdf(data)
    try:
        _validate_page_index(page_index, len(doc))
        rect = fitz.Rect(*bbox)
        if rect.is_empty or rect.width <= 0 or rect.height <= 0:
            raise ValueError("Invalid text span rectangle")

        page = doc[page_index]
        page.add_redact_annot(rect, fill=None)
        page.apply_redactions(images=0, graphics=0, text=0)

        _insert_fitted_text(
            page,
            rect,
            text,
            _font_for_name(font),
            size,
            _rgb_from_int(color),
        )

        return doc.tobytes(garbage=4, deflate=True)
    finally:
        doc.close()
