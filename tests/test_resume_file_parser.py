from io import BytesIO

from docx import Document
from docx.oxml import OxmlElement, parse_xml

from app.services.resume_file_parser import extract_docx_text


def build_docx_with_text_box(text: str) -> bytes:
    """Build a DOCX whose text exists only inside a Word text box."""

    document = Document()
    paragraph = document.add_paragraph()
    text_box = OxmlElement("w:txbxContent")
    text_box_paragraph = OxmlElement("w:p")
    text_box_run = OxmlElement("w:r")
    text_box_text = OxmlElement("w:t")

    text_box_text.text = text
    text_box_run.append(text_box_text)
    text_box_paragraph.append(text_box_run)
    text_box.append(text_box_paragraph)
    paragraph._p.append(text_box)

    output = BytesIO()
    document.save(output)

    return output.getvalue()


def test_extract_docx_text_from_text_box() -> None:
    file_content = build_docx_with_text_box(
        "姓名：测试用户 技能：Python"
    )

    text = extract_docx_text(file_content)

    assert text == "姓名：测试用户 技能：Python"


def test_extract_docx_text_ignores_compatibility_fallback() -> None:
    document = Document()
    paragraph = document.add_paragraph()
    alternate_content = parse_xml(
        """
        <mc:AlternateContent
            xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006"
            xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"
        >
            <mc:Choice Requires="wps">
                <w:p>
                    <w:r>
                        <w:t>兼容内容</w:t>
                    </w:r>
                </w:p>
            </mc:Choice>
            <mc:Fallback>
                <w:p>
                    <w:r>
                        <w:t>兼容内容</w:t>
                    </w:r>
                </w:p>
            </mc:Fallback>
        </mc:AlternateContent>
        """.strip()
    )
    paragraph._p.append(alternate_content)

    output = BytesIO()
    document.save(output)

    text = extract_docx_text(output.getvalue())

    assert text == "兼容内容"
