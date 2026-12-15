"""Generate resume HTML previews and PDFs with Microsoft Edge."""

import asyncio
import re
from collections.abc import Sequence
from pathlib import Path
from typing import cast

from jinja2 import Environment, FileSystemLoader, select_autoescape
from markupsafe import Markup, escape
from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import sync_playwright
from pydantic import ValidationError

from app.database.models import Resume
from app.schemas.resume import (
    HEX_COLOR_PATTERN,
    ResumeCreate,
    ResumeLayoutSettings,
    ResumePhotoShape,
    ResumeResponse,
    ResumeTemplateName,
)


class ResumePDFError(Exception):
    """Raised when a resume HTML preview or PDF cannot be generated."""

APP_DIR = Path(__file__).resolve().parent.parent

TEMPLATE_DIR = APP_DIR / "templates"
CSS_PATH = APP_DIR / "static" / "css" / "resume_pdf.css"

ResumeSource = Resume | ResumeCreate | ResumeResponse

VALID_RESUME_TEMPLATES: tuple[ResumeTemplateName, ...] = (
    "professional",
    "modern",
    "minimal",
)

ALL_RESUME_SECTIONS: tuple[str, ...] = (
    "education",
    "work_experience",
    "project_experience",
    "skills",
    "summary",
)


def normalize_template_name(
    template: str | None,
) -> ResumeTemplateName:
    """Validate and normalize a resume template identifier."""

    if template in VALID_RESUME_TEMPLATES:
        return cast(ResumeTemplateName, template)

    return "professional"


def normalize_accent_color(
    accent_color: str | None,
) -> str | None:
    """Validate and normalize a #RRGGBB theme accent color."""

    if not accent_color:
        return None

    normalized = accent_color.strip().lower()
    if not HEX_COLOR_PATTERN.match(normalized):
        return None

    return normalized


def _mix_hex_colors(
    color_a: str,
    color_b: str,
    weight_a: float,
) -> str:
    """Blend two #RRGGBB hex colors using weight_a in [0, 1]."""

    clamped = max(0.0, min(1.0, weight_a))
    ar = int(color_a[1:3], 16)
    ag = int(color_a[3:5], 16)
    ab = int(color_a[5:7], 16)
    br = int(color_b[1:3], 16)
    bg = int(color_b[3:5], 16)
    bb = int(color_b[5:7], 16)

    rr = round(ar * clamped + br * (1.0 - clamped))
    rg = round(ag * clamped + bg * (1.0 - clamped))
    rb = round(ab * clamped + bb * (1.0 - clamped))

    return f"#{rr:02x}{rg:02x}{rb:02x}"


def build_theme_override_css(
    accent_color: str | None,
) -> str:
    """Build safe CSS variable overrides for a custom accent color."""

    safe_color = normalize_accent_color(accent_color)
    if not safe_color:
        return ""

    accent_soft = _mix_hex_colors(safe_color, "#ffffff", 0.08)
    accent_border = _mix_hex_colors(safe_color, "#ffffff", 0.24)
    highlight_ink = _mix_hex_colors(safe_color, "#000000", 0.72)

    return f"""
        body.template-professional,
        body.template-modern,
        body.template-minimal {{
            --accent: {safe_color};
            --accent-soft: {accent_soft};
            --accent-border: {accent_border};
            --rule-strong: {safe_color};
            --highlight-ink: {highlight_ink};
        }}
    """


def normalize_resume_data(
    resume: ResumeSource,
) -> dict:
    """Convert database or Pydantic resume data into a dictionary."""

    if isinstance(resume, ResumeCreate):
        return resume.model_dump()

    return ResumeResponse.model_validate(
        resume
    ).model_dump()


def extract_layout_settings(
    resume_data: dict,
) -> ResumeLayoutSettings:
    """Safely parse persisted layout settings from resume data."""

    raw_settings = resume_data.get("layout_settings")
    if isinstance(raw_settings, ResumeLayoutSettings):
        return raw_settings

    if isinstance(raw_settings, dict):
        try:
            return ResumeLayoutSettings.model_validate(
                raw_settings
            )
        except ValidationError:
            return ResumeLayoutSettings()

    return ResumeLayoutSettings()


def resolve_section_order(
    resume_data: dict,
    custom_order: Sequence[str] | None = None,
) -> list[str]:
    """Determine the display order of resume sections."""

    has_work = bool(resume_data.get("work_experience"))

    default_order = (
        [
            "work_experience",
            "project_experience",
            "skills",
            "education",
            "summary",
        ]
        if has_work
        else [
            "education",
            "project_experience",
            "skills",
            "summary",
            "work_experience",
        ]
    )

    if not custom_order:
        return default_order

    ordered: list[str] = []

    for section_name in custom_order:
        if (
            section_name in ALL_RESUME_SECTIONS
            and section_name not in ordered
        ):
            ordered.append(section_name)

    for section_name in default_order:
        if section_name not in ordered:
            ordered.append(section_name)

    return ordered


def parse_skill_groups(
    skills: list[str] | None,
) -> list[dict[str, str]] | None:
    """Group skills when entries follow 'Category: items' format."""

    cleaned = [
        str(skill).strip()
        for skill in (skills or [])
        if str(skill).strip()
    ]

    if not cleaned:
        return None

    parsed: list[dict[str, str]] = []
    labeled_count = 0

    for item in cleaned:
        match = re.match(
            r"^([^:：]{1,12})[:：]\s*(.+)$",
            item,
        )
        if match:
            labeled_count += 1
            parsed.append(
                {
                    "label": match.group(1).strip(),
                    "value": match.group(2).strip(),
                }
            )
        else:
            parsed.append({"label": "", "value": item})

    if labeled_count == 0 or labeled_count * 2 < len(cleaned):
        return None

    return parsed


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
    highlight_keywords: list[str] | None = None,
    template: str | None = None,
    accent_color: str | None = None,
    section_order: list[str] | None = None,
    show_photo: bool | None = None,
    photo_shape: ResumePhotoShape | None = None,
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

        saved_settings = extract_layout_settings(
            resume_data
        )

        has_saved_photo = bool(saved_settings.photo_data_url)

        pdf_css = CSS_PATH.read_text(
            encoding="utf-8"
        )

        selected_template = normalize_template_name(
            template
            if template is not None
            else saved_settings.template
        )

        resolved_accent = (
            accent_color
            if accent_color is not None
            else saved_settings.accent_color
        )
        theme_css = build_theme_override_css(
            resolved_accent
        )

        effective_custom_order = (
            section_order
            if section_order is not None
            else saved_settings.section_order
        )

        resolved_section_order = resolve_section_order(
            resume_data=resume_data,
            custom_order=effective_custom_order,
        )

        resolved_show_photo = (
            show_photo
            if show_photo is not None
            else saved_settings.show_photo
        )

        should_render_photo = bool(
            resolved_show_photo and has_saved_photo
        )
        safe_photo_url = (
            saved_settings.photo_data_url
            if should_render_photo
            else None
        )

        resolved_photo_shape: ResumePhotoShape = (
            photo_shape
            if photo_shape in ("rect", "rounded")
            else saved_settings.photo_shape
        )

        skill_groups = parse_skill_groups(
            resume_data.get("skills")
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

        jinja_template = environment.get_template(
            "pdf/resume.html"
        )

        return jinja_template.render(
            resume=resume_data,
            pdf_css=pdf_css,
            theme_css=theme_css,
            template_name=selected_template,
            section_order=resolved_section_order,
            skill_groups=skill_groups,
            highlight_keywords=safe_highlight_keywords,
            highlight_text=highlight_text,
            show_photo=should_render_photo,
            photo_data_url=safe_photo_url,
            photo_shape=resolved_photo_shape,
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

                page.evaluate(
                    "() => document.fonts ? document.fonts.ready : Promise.resolve()"
                )

                page.emulate_media(
                    media="print",
                )

                pdf_bytes = page.pdf(
                    format="A4",
                    print_background=True,
                    prefer_css_page_size=True,
                    display_header_footer=False,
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
    highlight_keywords: list[str] | None = None,
    template: str | None = None,
    accent_color: str | None = None,
    section_order: list[str] | None = None,
    show_photo: bool | None = None,
    photo_shape: ResumePhotoShape | None = None,
) -> bytes:
    """Generate a PDF without blocking the FastAPI event loop."""

    html = build_resume_html(
        resume,
        highlight_keywords=highlight_keywords,
        template=template,
        accent_color=accent_color,
        section_order=section_order,
        show_photo=show_photo,
        photo_shape=photo_shape,
    )

    return await asyncio.to_thread(
        render_pdf_with_edge,
        html,
    )
