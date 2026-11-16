from io import BytesIO
from typing import Any
from pathlib import Path

from docx import Document
from docx.oxml.ns import qn
from pypdf import PdfReader


SUPPORTED_RESUME_EXTENSIONS = {".pdf", ".docx"}

MAX_RESUME_FILE_SIZE = 10 * 1024 * 1024

MC_FALLBACK_TAG = (
    "{http://schemas.openxmlformats.org/"
    "markup-compatibility/2006}Fallback"
)


class ResumeFileParsingError(Exception):
    """Raised when an uploaded resume cannot be parsed."""

    pass


def normalize_text(text: str) -> str:
    """Remove excessive blank lines and surrounding spaces."""

    lines = [
        line.strip()
        for line in text.replace("\r\n", "\n").split("\n")
    ]

    normalized_lines = []
    previous_line_was_blank = False

    for line in lines:
        if line:
            normalized_lines.append(line)
            previous_line_was_blank = False
            continue

        if not previous_line_was_blank:
            normalized_lines.append("")
            previous_line_was_blank = True

    return "\n".join(normalized_lines).strip()


def extract_pdf_text(file_content: bytes) -> str:
    """Extract text from a text-based PDF file."""

    try:
        reader = PdfReader(BytesIO(file_content))
    except Exception as exc:
        raise ResumeFileParsingError(
            "无法读取 PDF 文件，文件可能已损坏"
        ) from exc

    if reader.is_encrypted:
        try:
            unlock_result = reader.decrypt("")
        except Exception as exc:
            raise ResumeFileParsingError(
                "PDF 文件已加密，暂时无法解析"
            ) from exc

        if not unlock_result:
            raise ResumeFileParsingError(
                "PDF 文件已加密，请先移除密码"
            )

    page_texts = []

    for page in reader.pages:
        try:
            page_text = page.extract_text() or ""
        except Exception:
            page_text = ""

        if page_text.strip():
            page_texts.append(page_text)

    text = normalize_text("\n\n".join(page_texts))

    if not text:
        raise ResumeFileParsingError(
            "未从 PDF 中提取到有效文本，"
            "该文件可能是扫描件"
        )

    return text


def extract_docx_embedded_text(document: Any) -> str:
    """Extract body text including content stored in Word text boxes."""

    paragraph_parts: dict[object, list[str]] = {}
    paragraph_order: list[object] = []

    for element in document.element.body.iter():
        if element.tag not in {
            qn("w:t"),
            qn("w:tab"),
            qn("w:br"),
            qn("w:cr"),
        }:
            continue

        ancestor = element.getparent()
        is_fallback_content = False
        paragraph = None

        while ancestor is not None:
            if ancestor.tag == MC_FALLBACK_TAG:
                is_fallback_content = True
                break

            if (
                paragraph is None
                and ancestor.tag == qn("w:p")
            ):
                paragraph = ancestor

            ancestor = ancestor.getparent()

        if is_fallback_content or paragraph is None:
            continue

        if paragraph not in paragraph_parts:
            paragraph_parts[paragraph] = []
            paragraph_order.append(paragraph)

        if element.tag == qn("w:t"):
            paragraph_parts[paragraph].append(element.text or "")
        elif element.tag == qn("w:tab"):
            paragraph_parts[paragraph].append("\t")
        else:
            paragraph_parts[paragraph].append("\n")

    paragraphs = []

    for paragraph in paragraph_order:
        paragraph_text = "".join(
            paragraph_parts[paragraph]
        ).strip()

        if paragraph_text:
            paragraphs.append(paragraph_text)

    return normalize_text("\n".join(paragraphs))


def extract_docx_text(file_content: bytes) -> str:
    """Extract paragraphs and table content from a DOCX file."""

    try:
        document = Document(BytesIO(file_content))
    except Exception as exc:
        raise ResumeFileParsingError(
            "无法读取 DOCX 文件，文件可能已损坏"
        ) from exc

    text_parts = []

    for paragraph in document.paragraphs:
        paragraph_text = paragraph.text.strip()

        if paragraph_text:
            text_parts.append(paragraph_text)

    for table in document.tables:
        for row in table.rows:
            cell_texts = [
                cell.text.strip()
                for cell in row.cells
                if cell.text.strip()
            ]

            if cell_texts:
                text_parts.append(" | ".join(cell_texts))

    text = normalize_text("\n".join(text_parts))

    if not text:
        text = extract_docx_embedded_text(document)

    if not text:
        raise ResumeFileParsingError(
            "未从 DOCX 中提取到有效文本"
        )

    return text


def extract_resume_text(
    filename: str | None,
    file_content: bytes,
) -> str:
    """Validate a resume file and extract its text."""

    if not filename:
        raise ResumeFileParsingError(
            "上传文件缺少文件名"
        )

    extension = Path(filename).suffix.lower()

    if extension not in SUPPORTED_RESUME_EXTENSIONS:
        raise ResumeFileParsingError(
            "仅支持 PDF 和 DOCX 格式的简历"
        )

    if not file_content:
        raise ResumeFileParsingError(
            "上传的简历文件为空"
        )

    if len(file_content) > MAX_RESUME_FILE_SIZE:
        raise ResumeFileParsingError(
            "简历文件不能超过 10 MB"
        )

    if extension == ".pdf":
        return extract_pdf_text(file_content)

    return extract_docx_text(file_content)
