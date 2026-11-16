"""Inspect resume PDFs and render pages for AI review."""

from typing import Any

import pymupdf

from app.schemas.resume import ResumeQualityMetrics


class ResumeQualityCheckError(Exception):
    """Raised when a generated resume PDF cannot be inspected."""

    pass


def _is_footer_text(text: str) -> bool:
    """Return whether a text block belongs to the PDF footer."""

    normalized = " ".join(text.split())

    return (
        "JobPilot 生成" in normalized
        or normalized.replace(" ", "").startswith(
            "JobPilot生成"
        )
    )


def _get_content_blocks(
    page: pymupdf.Page,
) -> list[tuple[Any, ...]]:
    """Return visible content blocks, excluding the footer."""

    content_blocks = []

    for block in page.get_text("blocks"):
        text = str(block[4]).strip()

        if not text:
            continue

        if _is_footer_text(text):
            continue

        content_blocks.append(block)

    return content_blocks


def _get_minimum_font_size(
    document: pymupdf.Document,
) -> float | None:
    """Find the smallest non-footer font size in the PDF."""

    font_sizes: list[float] = []

    for page in document:
        page_data = page.get_text("dict")
        if not isinstance(page_data, dict):
            continue

        for block in page_data.get("blocks", []):
            for line in block.get("lines", []):
                spans = line.get("spans", [])

                line_text = "".join(
                    str(span.get("text", ""))
                    for span in spans
                )

                if _is_footer_text(line_text):
                    continue

                for span in spans:
                    text = str(
                        span.get("text", "")
                    ).strip()

                    size = span.get("size")

                    if text and isinstance(
                        size,
                        int | float,
                    ):
                        font_sizes.append(
                            float(size)
                        )

    if not font_sizes:
        return None

    return round(min(font_sizes), 2)


def analyze_resume_pdf(
    pdf_bytes: bytes,
    required_fields: dict[str, str | None] | None = None,
) -> ResumeQualityMetrics:
    """Measure objective layout properties of a resume PDF."""

    if not pdf_bytes:
        raise ResumeQualityCheckError(
            "PDF 内容为空"
        )

    try:
        document = pymupdf.open(
            stream=pdf_bytes,
            filetype="pdf",
        )

    except Exception as exc:
        raise ResumeQualityCheckError(
            "无法读取生成的简历 PDF"
        ) from exc

    try:
        page_count = document.page_count

        if page_count < 1:
            raise ResumeQualityCheckError(
                "生成的 PDF 没有有效页面"
            )

        blank_pages = []
        all_text_parts = []
        has_horizontal_overflow = False

        for page_index in range(document.page_count):
            page = document.load_page(page_index)
            blocks = _get_content_blocks(page)

            page_text = "\n".join(
                str(block[4]).strip()
                for block in blocks
            )

            all_text_parts.append(page_text)

            if len("".join(page_text.split())) < 20:
                blank_pages.append(page_index + 1)

            page_width = float(page.rect.width)

            for block in blocks:
                x0 = float(block[0])
                x1 = float(block[2])

                if x0 < -1 or x1 > page_width + 1:
                    has_horizontal_overflow = True

        last_page = document[-1]
        last_page_blocks = _get_content_blocks(
            last_page
        )

        if last_page_blocks:
            content_top = min(
                float(block[1])
                for block in last_page_blocks
            )
            content_bottom = max(
                float(block[3])
                for block in last_page_blocks
            )

            usable_height = max(
                float(last_page.rect.height) - 72,
                1,
            )

            last_page_usage_ratio = round(
                min(
                    1.0,
                    max(
                        0.0,
                        (
                            content_bottom
                            - content_top
                        )
                        / usable_height,
                    ),
                ),
                3,
            )
        else:
            last_page_usage_ratio = 0.0

        complete_text = "\n".join(
            all_text_parts
        )

        missing_required_fields = []

        for field_name, field_value in (
            required_fields or {}
        ).items():
            if (
                field_value
                and str(field_value).strip()
                not in complete_text
            ):
                missing_required_fields.append(
                    field_name
                )

        return ResumeQualityMetrics(
            page_count=page_count,
            has_blank_page=bool(blank_pages),
            has_horizontal_overflow=(
                has_horizontal_overflow
            ),
            minimum_font_size=(
                _get_minimum_font_size(document)
            ),
            last_page_usage_ratio=(
                last_page_usage_ratio
            ),
            missing_required_fields=(
                missing_required_fields
            ),
        )

    finally:
        document.close()


def render_pdf_pages(
    pdf_bytes: bytes,
    *,
    max_pages: int = 2,
    scale: float = 1.5,
) -> list[bytes]:
    """Render the first PDF pages as PNG images in memory."""

    if max_pages < 1:
        raise ValueError(
            "max_pages 必须大于或等于 1"
        )

    try:
        document = pymupdf.open(
            stream=pdf_bytes,
            filetype="pdf",
        )

    except Exception as exc:
        raise ResumeQualityCheckError(
            "无法打开 PDF 并生成审核图片"
        ) from exc

    try:
        page_images = []

        render_count = min(
            document.page_count,
            max_pages,
        )

        matrix = pymupdf.Matrix(
            scale,
            scale,
        )

        for page_index in range(render_count):
            page = document[page_index]

            pixmap = page.get_pixmap(
                matrix=matrix,
                alpha=False,
            )

            page_images.append(
                pixmap.tobytes("png")
            )

        return page_images

    finally:
        document.close()
