import re

from markupsafe import Markup, escape
"""Generate resume PDFs with HTML, CSS, and Microsoft Edge."""

import asyncio
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape
from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import sync_playwright

from app.database.models import Resume
from app.schemas.resume import (
    ResumeCreate,
    ResumeLayoutPlan,
    ResumeResponse,
)
from app.services.resume_pdf import ResumePDFError
from copy import deepcopy

APP_DIR = Path(__file__).resolve().parent.parent

TEMPLATE_DIR = APP_DIR / "templates"
CSS_PATH = APP_DIR / "static" / "css" / "resume_pdf.css"

ResumeSource = Resume | ResumeCreate | ResumeResponse


def normalize_resume_data(
    resume: ResumeSource,
) -> dict:
    """Convert database or Pydantic resume data into a dictionary."""

    if isinstance(resume, ResumeCreate):
        return resume.model_dump()

    return ResumeResponse.model_validate(
        resume
    ).model_dump()


def mask_private_value(
    value: str | None,
) -> str | None:
    """Mask text while approximately preserving its length."""

    if not value:
        return value

    return "".join(
        character
        if character in {"@", ".", "-", "_", " "}
        else "*"
        for character in value
    )


def redact_resume_data(
    resume_data: dict,
) -> dict:
    """Remove private information from an AI review copy."""

    redacted_data = deepcopy(resume_data)

    redacted_data["resume_name"] = "脱敏审核简历"
    redacted_data["full_name"] = mask_private_value(
        redacted_data.get("full_name")
    )
    redacted_data["phone"] = mask_private_value(
        redacted_data.get("phone")
    )
    redacted_data["email"] = mask_private_value(
        redacted_data.get("email")
    )
    redacted_data["location"] = mask_private_value(
        redacted_data.get("location")
    )
    redacted_data["raw_text"] = None

    return redacted_data

def build_layout_override_css(
    layout_plan: ResumeLayoutPlan | None,
) -> str:
    """Build safe CSS overrides from an AI layout plan."""

    if layout_plan is None:
        return ""

    density_factors = {
        "compact": 0.82,
        "standard": 1.0,
        "comfortable": 1.1,
    }

    density_factor = density_factors[
        layout_plan.density
    ]

    spacing_factor = (
        layout_plan.spacing_scale
        * density_factor
    )

    font_scale = layout_plan.font_scale

    body_font_size = max(
        8.5,
        9.0 * font_scale,
    )

    summary_font_size = max(
        8.7,
        9.5 * font_scale,
    )

    small_font_size = max(
        8.5,
        8.5 * font_scale,
    )

    title_font_size = max(
        9.5,
        10.3 * font_scale,
    )

    return f"""
        .resume-header {{
            padding-bottom:
                {11 * spacing_factor:.2f}px;
        }}

        .resume-header h1 {{
            font-size:
                {23 * font_scale:.2f}pt;
        }}

        .resume-section {{
            margin-top:
                {11 * spacing_factor:.2f}px;
        }}

        .resume-section > h2 {{
            margin-bottom:
                {7 * spacing_factor:.2f}px;
        }}

        .resume-entry {{
            margin-bottom:
                {8 * spacing_factor:.2f}px;
        }}

        .entry-heading {{
            margin-bottom:
                {3 * spacing_factor:.2f}px;
        }}

        .entry-heading h3 {{
            font-size:
                {title_font_size:.2f}pt;
        }}

        .summary-text {{
            font-size:
                {summary_font_size:.2f}pt;
            line-height:
                {1.55 * spacing_factor:.3f};
        }}

        .entry-description,
        .technology-list,
        .achievement-list {{
            font-size:
                {body_font_size:.2f}pt;
            line-height:
                {1.5 * spacing_factor:.3f};
        }}

        .contact-list,
        .skill-item,
        .entry-date {{
            font-size:
                {small_font_size:.2f}pt;
        }}

        .skill-list {{
            gap:
                {5 * spacing_factor:.2f}px
                {6 * spacing_factor:.2f}px;
        }}

        .skill-item {{
            padding:
                {3 * spacing_factor:.2f}px
                {9 * spacing_factor:.2f}px;
        }}

        .achievement-list li {{
            margin:
                {2 * spacing_factor:.2f}px 0;
        }}
    """
def normalize_highlight_keywords(
    keywords: list[str] | None,
) -> list[str]:
    """Normalize externally selected highlight keywords."""

    normalized_keywords: list[str] = []
    seen_keywords: set[str] = set()

    for keyword in keywords or []:
        if not isinstance(keyword, str):
            continue

        normalized = keyword.strip()

        if len(normalized) < 2:
            continue

        identity = normalized.casefold()

        if identity in seen_keywords:
            continue

        seen_keywords.add(identity)
        normalized_keywords.append(normalized)

    return sorted(
        normalized_keywords,
        key=len,
        reverse=True,
    )[:18]


def highlight_text(
    value: str | None,
    keywords: list[str],
) -> Markup:
    """Safely wrap selected original phrases in strong tags."""

    text = str(value or "")

    if not text or not keywords:
        return Markup(escape(text))

    pattern = re.compile(
        "|".join(
            re.escape(keyword)
            for keyword in keywords
        ),
        flags=re.IGNORECASE,
    )

    result_parts: list[str] = []
    previous_end = 0

    for match in pattern.finditer(text):
        result_parts.append(
            str(
                escape(
                    text[
                        previous_end:match.start()
                    ]
                )
            )
        )

        result_parts.append(
            '<strong class="keyword-highlight">'
            f"{escape(match.group(0))}"
            "</strong>"
        )

        previous_end = match.end()

    result_parts.append(
        str(escape(text[previous_end:]))
    )

    return Markup("".join(result_parts))

def build_resume_html(
        resume: ResumeSource,
        *,
        redact_private_data: bool = False,
        layout_plan: ResumeLayoutPlan | None = None,
        highlight_keywords: list[str] | None = None,
    ) -> str:
    """Render one resume into a complete HTML document."""

    if not CSS_PATH.exists():
        raise ResumePDFError(
            f"未找到简历 PDF 样式文件：{CSS_PATH}"
        )

    try:
        resume_data = normalize_resume_data(
            resume
        )

        if redact_private_data:
            resume_data = redact_resume_data(
                resume_data
            )

        pdf_css = CSS_PATH.read_text(
            encoding="utf-8"
        )

        layout_css = build_layout_override_css(
            layout_plan
        )

        safe_highlight_keywords = (
            normalize_highlight_keywords(
                highlight_keywords
            )
        )

        environment = Environment(
            loader=FileSystemLoader(TEMPLATE_DIR),
            autoescape=select_autoescape(
                enabled_extensions=("html", "xml"),
                default_for_string=True,
            ),
        )

        template = environment.get_template(
            "pdf/resume.html"
        )

        return template.render(
            resume=resume_data,
            pdf_css=pdf_css,
            layout_css=layout_css,
            highlight_keywords=safe_highlight_keywords,
            highlight_text=highlight_text,
        )

    except ResumePDFError:
        raise

    except Exception as exc:
        raise ResumePDFError(
            "无法生成简历 HTML 内容："
            f"{type(exc).__name__}: {exc}"
        ) from exc


def render_pdf_with_edge(html: str) -> bytes:
    """Render HTML to PDF using the installed Microsoft Edge."""

    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(
                channel="msedge",
                headless=True,
            )

            try:
                page = browser.new_page()

                page.set_content(
                    html,
                    wait_until="load",
                )

                page.emulate_media(
                    media="print",
                )

                pdf_bytes = page.pdf(
                    format="A4",
                    print_background=True,
                    prefer_css_page_size=True,
                    display_header_footer=True,
                    header_template="<span></span>",
                    footer_template="""
                        <div style="
                            width: 100%;
                            padding: 0 14mm;
                            color: #9aa4b3;
                            font-family: 'Microsoft YaHei', sans-serif;
                            font-size: 8px;
                            text-align: center;
                        ">
                            JobPilot 生成 ·
                            <span class="pageNumber"></span>
                            /
                            <span class="totalPages"></span>
                        </div>
                    """,
                    margin={
                        "top": "12mm",
                        "right": "14mm",
                        "bottom": "13mm",
                        "left": "14mm",
                    },
                )

                if not pdf_bytes:
                    raise ResumePDFError(
                        "浏览器没有返回有效的 PDF 内容"
                    )

                return pdf_bytes

            finally:
                browser.close()

    except ResumePDFError:
        raise

    except PlaywrightError as exc:
        raise ResumePDFError(
            "无法使用 Microsoft Edge 生成 PDF："
            f"{exc}"
        ) from exc

    except Exception as exc:
        raise ResumePDFError(
            "浏览器渲染 PDF 时发生错误："
            f"{type(exc).__name__}: {exc}"
        ) from exc


async def generate_resume_html_pdf(
        resume: ResumeSource,
        *,
        redact_private_data: bool = False,
        layout_plan: ResumeLayoutPlan | None = None,
        highlight_keywords: list[str] | None = None,
    ) -> bytes:
    """Generate a PDF without blocking the FastAPI event loop."""

    html = build_resume_html(
        resume,
        redact_private_data=redact_private_data,
        layout_plan=layout_plan,
        highlight_keywords=highlight_keywords,
    )

    return await asyncio.to_thread(
        render_pdf_with_edge,
        html,
    )