from io import BytesIO
from html import escape
from pathlib import Path
from typing import Any

from reportlab.lib import colors
from reportlab.lib.colors import HexColor
from reportlab.lib.enums import TA_CENTER, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    KeepTogether,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from app.database.models import Resume


REGULAR_FONT_NAME = "JobPilotRegular"
BOLD_FONT_NAME = "JobPilotBold"

PAGE_WIDTH, PAGE_HEIGHT = A4
PAGE_MARGIN = 18 * mm
CONTENT_WIDTH = PAGE_WIDTH - PAGE_MARGIN * 2

_fonts_registered = False


class ResumePDFError(Exception):
    """Raised when a resume PDF cannot be generated."""

    pass


def register_resume_fonts() -> None:
    """Register an available Chinese font family."""

    global _fonts_registered

    if _fonts_registered:
        return

    font_candidates = [
        (
            Path("C:/Windows/Fonts/msyh.ttc"),
            Path("C:/Windows/Fonts/msyhbd.ttc"),
        ),
        (
            Path("C:/Windows/Fonts/simhei.ttf"),
            Path("C:/Windows/Fonts/simhei.ttf"),
        ),
        (
            Path(
                "/usr/share/fonts/opentype/noto/"
                "NotoSansCJK-Regular.ttc"
            ),
            Path(
                "/usr/share/fonts/opentype/noto/"
                "NotoSansCJK-Bold.ttc"
            ),
        ),
        (
            Path(
                "/usr/share/fonts/truetype/wqy/"
                "wqy-zenhei.ttc"
            ),
            Path(
                "/usr/share/fonts/truetype/wqy/"
                "wqy-zenhei.ttc"
            ),
        ),
        (
            Path("/System/Library/Fonts/PingFang.ttc"),
            Path("/System/Library/Fonts/PingFang.ttc"),
        ),
    ]

    for regular_path, bold_path in font_candidates:
        if not regular_path.exists():
            continue

        if not bold_path.exists():
            bold_path = regular_path

        try:
            pdfmetrics.registerFont(
                TTFont(
                    REGULAR_FONT_NAME,
                    str(regular_path),
                )
            )

            pdfmetrics.registerFont(
                TTFont(
                    BOLD_FONT_NAME,
                    str(bold_path),
                )
            )

            pdfmetrics.registerFontFamily(
                "JobPilotChinese",
                normal=REGULAR_FONT_NAME,
                bold=BOLD_FONT_NAME,
                italic=REGULAR_FONT_NAME,
                boldItalic=BOLD_FONT_NAME,
            )

            _fonts_registered = True
            return

        except Exception:
            continue

    raise ResumePDFError(
        "未找到可用于生成 PDF 的中文字体"
    )


def get_resume_pdf_styles() -> dict[str, ParagraphStyle]:
    """Return the styles used by the resume PDF."""

    styles = {
        "name": ParagraphStyle(
            name="ResumeName",
            fontName=BOLD_FONT_NAME,
            fontSize=22,
            leading=28,
            textColor=HexColor("#172033"),
            alignment=TA_CENTER,
            spaceAfter=4,
        ),
        "position": ParagraphStyle(
            name="ResumePosition",
            fontName=REGULAR_FONT_NAME,
            fontSize=11,
            leading=16,
            textColor=HexColor("#526176"),
            alignment=TA_CENTER,
            spaceAfter=6,
        ),
        "contact": ParagraphStyle(
            name="ResumeContact",
            fontName=REGULAR_FONT_NAME,
            fontSize=8.5,
            leading=13,
            textColor=HexColor("#6F7B8F"),
            alignment=TA_CENTER,
            spaceAfter=14,
        ),
        "section": ParagraphStyle(
            name="ResumeSection",
            fontName=BOLD_FONT_NAME,
            fontSize=12,
            leading=17,
            textColor=HexColor("#294C9B"),
            backColor=HexColor("#EDF3FF"),
            borderPadding=(6, 9, 6, 9),
            spaceBefore=7,
            spaceAfter=9,
        ),
        "body": ParagraphStyle(
            name="ResumeBody",
            fontName=REGULAR_FONT_NAME,
            fontSize=9.5,
            leading=16,
            textColor=HexColor("#3F4A5C"),
            spaceAfter=6,
        ),
        "entry_title": ParagraphStyle(
            name="ResumeEntryTitle",
            fontName=BOLD_FONT_NAME,
            fontSize=10.5,
            leading=15,
            textColor=HexColor("#202B3D"),
        ),
        "entry_subtitle": ParagraphStyle(
            name="ResumeEntrySubtitle",
            fontName=REGULAR_FONT_NAME,
            fontSize=9,
            leading=14,
            textColor=HexColor("#59667A"),
        ),
        "date": ParagraphStyle(
            name="ResumeDate",
            fontName=REGULAR_FONT_NAME,
            fontSize=8.5,
            leading=13,
            textColor=HexColor("#788397"),
            alignment=TA_RIGHT,
        ),
        "bullet": ParagraphStyle(
            name="ResumeBullet",
            fontName=REGULAR_FONT_NAME,
            fontSize=9,
            leading=15,
            leftIndent=10,
            firstLineIndent=-8,
            textColor=HexColor("#465267"),
            spaceAfter=3,
        ),
        "skill": ParagraphStyle(
            name="ResumeSkill",
            fontName=REGULAR_FONT_NAME,
            fontSize=9,
            leading=16,
            textColor=HexColor("#3B4F78"),
            spaceAfter=6,
        ),
        
    }

    for style in styles.values():
        style.wordWrap = "CJK"

    return styles


def get_item_value(
    item: dict[str, Any] | Any,
    field_name: str,
) -> Any:
    """Read a field from a dictionary or schema object."""

    if isinstance(item, dict):
        return item.get(field_name)

    return getattr(item, field_name, None)


def safe_text(value: Any) -> str:
    """Normalize extracted text before PDF rendering."""

    if value is None:
        return ""

    normalized = str(value)

    normalized = normalized.replace(
        "\r\n",
        "",
    )
    normalized = normalized.replace(
        "\n",
        "",
    )
    normalized = normalized.replace(
        "\r",
        "",
    )

    normalized = " ".join(
        normalized.split()
    )

    return escape(normalized)

def format_period(
    start_date: str | None,
    end_date: str | None,
) -> str:
    """Format one resume experience period."""

    if not start_date and not end_date:
        return ""

    start = start_date or "时间未填写"
    end = end_date or "至今"

    return f"{start} - {end}"


def build_entry_heading(
    title: str,
    subtitle: str | None,
    period: str,
    styles: dict[str, ParagraphStyle],
) -> Table:
    """Build a two-column experience heading."""

    title_parts = [
        f"<b>{safe_text(title)}</b>",
    ]

    if subtitle:
        title_parts.append(
            f"<br/><font color='#59667A'>"
            f"{safe_text(subtitle)}</font>"
        )

    table = Table(
        [
            [
                Paragraph(
                    "".join(title_parts),
                    styles["entry_title"],
                ),
                Paragraph(
                    safe_text(period),
                    styles["date"],
                ),
            ]
        ],
        colWidths=[
            CONTENT_WIDTH * 0.72,
            CONTENT_WIDTH * 0.28,
        ],
    )

    table.setStyle(
        TableStyle(
            [
                (
                    "VALIGN",
                    (0, 0),
                    (-1, -1),
                    "TOP",
                ),
                (
                    "LEFTPADDING",
                    (0, 0),
                    (-1, -1),
                    0,
                ),
                (
                    "RIGHTPADDING",
                    (0, 0),
                    (-1, -1),
                    0,
                ),
                (
                    "TOPPADDING",
                    (0, 0),
                    (-1, -1),
                    0,
                ),
                (
                    "BOTTOMPADDING",
                    (0, 0),
                    (-1, -1),
                    4,
                ),
            ]
        )
    )

    return table


def append_bullets(
    flowables: list[Any],
    items: list[str] | None,
    styles: dict[str, ParagraphStyle],
) -> None:
    """Append bullet paragraphs to a flowable list."""

    for item in items or []:
        if not item:
            continue

        flowables.append(
            Paragraph(
                f"- {safe_text(item)}",
                styles["bullet"],
            )
        )


def append_education(
    story: list[Any],
    education: list[Any],
    styles: dict[str, ParagraphStyle],
) -> None:
    """Append education experiences."""

    if not education:
        return

    story.append(
        Paragraph("教育经历", styles["section"])
    )

    for item in education:
        school = get_item_value(item, "school")
        major = get_item_value(item, "major")
        degree = get_item_value(item, "degree")
        description = get_item_value(
            item,
            "description",
        )

        subtitle_parts = [
            value
            for value in [major, degree]
            if value
        ]

        period = format_period(
            get_item_value(item, "start_date"),
            get_item_value(item, "end_date"),
        )

        content: list[Any] = [
            build_entry_heading(
                title=school or "学校未填写",
                subtitle=" / ".join(subtitle_parts),
                period=period,
                styles=styles,
            )
        ]

        if description:
            content.append(
                Paragraph(
                    safe_text(description),
                    styles["body"],
                )
            )

        content.append(Spacer(1, 5))

        story.append(KeepTogether(content))


def append_work_experience(
    story: list[Any],
    experiences: list[Any],
    styles: dict[str, ParagraphStyle],
) -> None:
    """Append work experiences."""

    if not experiences:
        return

    story.append(
        Paragraph("工作经历", styles["section"])
    )

    for item in experiences:
        period = format_period(
            get_item_value(item, "start_date"),
            get_item_value(item, "end_date"),
        )

        content: list[Any] = [
            build_entry_heading(
                title=(
                    get_item_value(item, "position")
                    or "职位未填写"
                ),
                subtitle=get_item_value(item, "company"),
                period=period,
                styles=styles,
            )
        ]

        description = get_item_value(
            item,
            "description",
        )

        if description:
            content.append(
                Paragraph(
                    safe_text(description),
                    styles["body"],
                )
            )

        append_bullets(
            flowables=content,
            items=get_item_value(
                item,
                "achievements",
            ),
            styles=styles,
        )

        content.append(Spacer(1, 5))

        story.append(KeepTogether(content))


def append_project_experience(
    story: list[Any],
    experiences: list[Any],
    styles: dict[str, ParagraphStyle],
) -> None:
    """Append project experiences."""

    if not experiences:
        return

    story.append(
        Paragraph("项目经历", styles["section"])
    )

    for item in experiences:
        period = format_period(
            get_item_value(item, "start_date"),
            get_item_value(item, "end_date"),
        )

        content: list[Any] = [
            build_entry_heading(
                title=(
                    get_item_value(item, "name")
                    or "项目名称未填写"
                ),
                subtitle=get_item_value(item, "role"),
                period=period,
                styles=styles,
            )
        ]

        description = get_item_value(
            item,
            "description",
        )

        if description:
            content.append(
                Paragraph(
                    safe_text(description),
                    styles["body"],
                )
            )

        technologies = get_item_value(
            item,
            "technologies",
        ) or []

        if technologies:
            content.append(
                Paragraph(
                    "<b>技术：</b>"
                    + safe_text(
                        " / ".join(technologies)
                    ),
                    styles["skill"],
                )
            )

        append_bullets(
            flowables=content,
            items=get_item_value(
                item,
                "achievements",
            ),
            styles=styles,
        )

        content.append(Spacer(1, 5))

        story.append(KeepTogether(content))


def draw_page_footer(canvas, document) -> None:
    """Draw a subtle footer on every PDF page."""

    canvas.saveState()

    canvas.setStrokeColor(HexColor("#DCE3EF"))
    canvas.setLineWidth(0.5)
    canvas.line(
        PAGE_MARGIN,
        13 * mm,
        PAGE_WIDTH - PAGE_MARGIN,
        13 * mm,
    )

    canvas.setFont(REGULAR_FONT_NAME, 7.5)
    canvas.setFillColor(HexColor("#8791A3"))

    canvas.drawString(
        PAGE_MARGIN,
        8.5 * mm,
        "JobPilot 生成",
    )

    canvas.drawRightString(
        PAGE_WIDTH - PAGE_MARGIN,
        8.5 * mm,
        f"第 {document.page} 页",
    )

    canvas.restoreState()


def generate_resume_pdf(resume: Resume) -> bytes:
    """Generate a polished PDF from one resume."""

    register_resume_fonts()
    styles = get_resume_pdf_styles()

    buffer = BytesIO()

    document = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=PAGE_MARGIN,
        leftMargin=PAGE_MARGIN,
        topMargin=16 * mm,
        bottomMargin=19 * mm,
        title=resume.resume_name,
        author="JobPilot",
    )

    story: list[Any] = []

    story.append(
        Paragraph(
            safe_text(resume.full_name),
            styles["name"],
        )
    )

    if resume.target_position:
        story.append(
            Paragraph(
                safe_text(resume.target_position),
                styles["position"],
            )
        )

    contact_parts = [
        value
        for value in [
            resume.phone,
            resume.email,
            resume.location,
        ]
        if value
    ]

    if contact_parts:
        story.append(
            Paragraph(
                safe_text(" | ".join(contact_parts)),
                styles["contact"],
            )
        )

    story.append(
        Table(
            [[""]],
            colWidths=[CONTENT_WIDTH],
            rowHeights=[1],
            style=TableStyle(
                [
                    (
                        "BACKGROUND",
                        (0, 0),
                        (-1, -1),
                        HexColor("#4967D8"),
                    )
                ]
            ),
        )
    )

    story.append(Spacer(1, 10))

    if resume.summary:
        story.append(
            Paragraph("职业概述", styles["section"])
        )
        story.append(
            Paragraph(
                safe_text(resume.summary),
                styles["body"],
            )
        )

    if resume.skills:
        story.append(
            Paragraph("核心技能", styles["section"])
        )
        story.append(
            Paragraph(
                safe_text(" / ".join(resume.skills)),
                styles["skill"],
            )
        )

    append_education(
        story=story,
        education=resume.education or [],
        styles=styles,
    )

    append_work_experience(
        story=story,
        experiences=resume.work_experience or [],
        styles=styles,
    )

    append_project_experience(
        story=story,
        experiences=resume.project_experience or [],
        styles=styles,
    )

    try:
        document.build(
            story,
            onFirstPage=draw_page_footer,
            onLaterPages=draw_page_footer,
        )

    except Exception as exc:
        raise ResumePDFError(
            "简历 PDF 生成失败"
        ) from exc

    pdf_bytes = buffer.getvalue()
    buffer.close()

    if not pdf_bytes.startswith(b"%PDF"):
        raise ResumePDFError(
            "生成的文件不是有效 PDF"
        )

    return pdf_bytes