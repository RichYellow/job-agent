"""Generate resume HTML previews and PDFs with Microsoft Edge."""

import asyncio
import re
from copy import deepcopy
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
    ResumeLayoutPlan,
    ResumeLayoutSettings,
    ResumePhotoShape,
    ResumeResponse,
    ResumeTemplateName,
)
from app.services.resume_pdf import ResumePDFError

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

    raw_settings = redacted_data.get("layout_settings")
    if isinstance(raw_settings, dict):
        raw_settings["photo_data_url"] = None

    return redacted_data


def resolve_section_order(
    resume_data: dict,
    layout_plan: ResumeLayoutPlan | None = None,
    custom_order: list[str] | None = None,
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

    preferred_order: list[str] | None = None

    if custom_order:
        preferred_order = list(custom_order)
    elif layout_plan is not None and layout_plan.section_order:
        preferred_order = list(layout_plan.section_order)

    if not preferred_order:
        return default_order

    ordered: list[str] = []

    for section_name in preferred_order:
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


def build_layout_override_css(
    layout_plan: ResumeLayoutPlan | None,
) -> str:
    """Build safe CSS overrides from an AI layout plan."""

    if layout_plan is None:
        return ""

    density_factors = {
        "compact": 0.86,
        "standard": 1.0,
        "comfortable": 1.08,
    }

    density_factor = density_factors[
        layout_plan.density
    ]

    spacing_factor = max(
        0.74,
        min(
            1.18,
            layout_plan.spacing_scale * density_factor,
        ),
    )

    font_scale = layout_plan.font_scale

    body_font_size = max(8.5, 9.1 * font_scale)
    summary_font_size = max(8.6, 9.2 * font_scale)
    small_font_size = max(8.5, 8.6 * font_scale)
    title_font_size = max(9.3, 9.9 * font_scale)
    section_title_size = max(9.8, 10.5 * font_scale)

    # 限制行高在舒适阅读范围内，防止压缩模式导致上下行文字重叠
    body_line_height = max(
        1.34,
        min(1.56, 1.46 * (0.72 + 0.28 * spacing_factor)),
    )
    summary_line_height = max(
        1.36,
        min(1.58, 1.50 * (0.72 + 0.28 * spacing_factor)),
    )

    return f"""
        .resume-header h1 {{
            font-size: {18.5 * font_scale:.2f}pt;
        }}

        .resume-section {{
            margin-top: {13 * spacing_factor:.2f}px;
        }}

        body.template-minimal .resume-section {{
            padding-top: {12 * spacing_factor:.2f}px;
        }}

        body.template-minimal .resume-header + .resume-section {{
            padding-top: 0;
        }}

        .section-title {{
            font-size: {section_title_size:.2f}pt;
            margin-bottom: {7 * spacing_factor:.2f}px;
        }}

        .resume-entry {{
            margin-bottom: {10 * spacing_factor:.2f}px;
        }}

        .entry-heading {{
            margin-bottom: {2.5 * spacing_factor:.2f}px;
        }}

        .entry-heading h3 {{
            font-size: {title_font_size:.2f}pt;
        }}

        .summary-text {{
            font-size: {summary_font_size:.2f}pt;
            line-height: {summary_line_height:.3f};
        }}

        .entry-description,
        .achievement-list,
        .skill-group-item,
        body.template-professional .skill-list,
        body.template-minimal .skill-list {{
            font-size: {body_font_size:.2f}pt;
            line-height: {body_line_height:.3f};
        }}

        .contact-list,
        .entry-date,
        .technology-list,
        body.template-modern .skill-item {{
            font-size: {small_font_size:.2f}pt;
        }}

        .achievement-list li {{
            margin: {2.5 * spacing_factor:.2f}px 0;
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

        if redact_private_data:
            resume_data = redact_resume_data(
                resume_data
            )

        pdf_css = CSS_PATH.read_text(
            encoding="utf-8"
        )

        selected_template = normalize_template_name(
            template
            if template is not None
            else (
                layout_plan.template
                if layout_plan is not None
                else saved_settings.template
            )
        )

        resolved_accent = (
            accent_color
            if accent_color is not None
            else saved_settings.accent_color
        )
        theme_css = build_theme_override_css(
            resolved_accent
        )

        layout_css = build_layout_override_css(
            layout_plan
        )

        effective_custom_order = (
            section_order
            if section_order is not None
            else (
                None
                if layout_plan is not None
                else saved_settings.section_order
            )
        )

        resolved_section_order = resolve_section_order(
            resume_data=resume_data,
            layout_plan=layout_plan,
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
        photo_redacted = bool(
            should_render_photo and redact_private_data
        )
        safe_photo_url = (
            None
            if photo_redacted or not should_render_photo
            else saved_settings.photo_data_url
        )

        resolved_photo_shape: ResumePhotoShape = (
            photo_shape
            if photo_shape in ("rect", "rounded")
            else saved_settings.photo_shape
        )

        highlighted_project_indexes = set(
            layout_plan.highlighted_project_indexes
            if layout_plan is not None
            else []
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
            layout_css=layout_css,
            template_name=selected_template,
            section_order=resolved_section_order,
            highlighted_project_indexes=highlighted_project_indexes,
            skill_groups=skill_groups,
            highlight_keywords=safe_highlight_keywords,
            highlight_text=highlight_text,
            show_photo=should_render_photo,
            photo_redacted=photo_redacted,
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
    redact_private_data: bool = False,
    layout_plan: ResumeLayoutPlan | None = None,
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
        redact_private_data=redact_private_data,
        layout_plan=layout_plan,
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
