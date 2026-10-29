"""Select important resume phrases without rewriting content."""

import json

from typing import Any
from pydantic import ValidationError

from app.database.models import Resume
from app.schemas.resume import ResumeHighlightResult
from app.services.llm_client import (
    LLMClientError,
    OpenAICompatibleClient,
)


class ResumeHighlightingError(Exception):
    """Raised when resume highlights cannot be generated."""

    pass

def get_item_value(
    item: dict[str, Any] | Any,
    field_name: str,
) -> Any:
    """Read a field from a dictionary or object."""

    if isinstance(item, dict):
        return item.get(field_name)

    return getattr(item, field_name, None)


def build_experience_targets(
    resume: Resume,
) -> list[dict[str, Any]]:
    """Build entries that must each receive a highlight."""

    targets: list[dict[str, Any]] = []

    section_definitions = [
        (
            "education",
            resume.education or [],
            "school",
        ),
        (
            "work_experience",
            resume.work_experience or [],
            "company",
        ),
        (
            "project_experience",
            resume.project_experience or [],
            "name",
        ),
    ]

    for (
        section_name,
        entries,
        label_field,
    ) in section_definitions:
        for index, item in enumerate(entries):
            content_parts: list[str] = []

            description = get_item_value(
                item,
                "description",
            )

            if description:
                content_parts.append(
                    str(description)
                )

            achievements = get_item_value(
                item,
                "achievements",
            )

            if isinstance(achievements, list):
                content_parts.extend(
                    str(value)
                    for value in achievements
                    if value
                )
            elif achievements:
                content_parts.append(
                    str(achievements)
                )

            # 没有正文的经历不强制加粗，因为标题本身已经加粗
            if not content_parts:
                continue

            label = (
                get_item_value(
                    item,
                    label_field,
                )
                or f"{section_name}-{index + 1}"
            )

            targets.append(
                {
                    "id": (
                        f"{section_name}[{index}]"
                    ),
                    "section": section_name,
                    "index": index,
                    "label": str(label),
                    "content": content_parts,
                }
            )

    return targets


def find_uncovered_experiences(
    resume: Resume,
    keywords: list[str],
) -> list[str]:
    """Return experience IDs without a matching keyword."""

    normalized_keywords = [
        keyword.strip().casefold()
        for keyword in keywords
        if keyword.strip()
    ]

    uncovered_ids: list[str] = []

    for target in build_experience_targets(
        resume
    ):
        target_text = "\n".join(
            target["content"]
        ).casefold()

        is_covered = any(
            keyword in target_text
            for keyword in normalized_keywords
        )

        if not is_covered:
            uncovered_ids.append(
                target["id"]
            )

    return uncovered_ids


def merge_highlight_keywords(
    *keyword_groups: list[str],
) -> list[str]:
    """Merge and deduplicate keyword groups."""

    merged_keywords: list[str] = []
    seen_keywords: set[str] = set()

    for keyword_group in keyword_groups:
        for keyword in keyword_group:
            normalized = keyword.strip()

            if not normalized:
                continue

            identity = normalized.casefold()

            if identity in seen_keywords:
                continue

            seen_keywords.add(identity)
            merged_keywords.append(normalized)

            if len(merged_keywords) >= 18:
                return merged_keywords

    return merged_keywords

def build_resume_highlight_prompt(
    resume: Resume,
) -> str:
    """Build a prompt for selecting exact resume phrases."""

    experience_targets = (
        build_experience_targets(resume)
    )

    return f"""
你是一名专业的技术岗位简历编辑。

请从每条教育经历、工作经历和项目经历的正文中，
选择最值得加粗的原文短语。

选择标准：
1. 优先选择量化成果、业务规模、性能指标等能够体现个人价值和项目价值的短语，如果项目涉及数据量特别大，请重点标注。
2. 优先选择竞赛奖项、排名和关键贡献，如果绩点和排名靠前，请重点标注，如果涉及竞赛奖项，请重点标注。
3. 优先选择能够体现个人价值的职责或成果。
4. 每条经历至少选择 1 个、最多选择 4个短语。
5. 只有在没有成果可选时，才选择核心技术词。

严格规则：
1. 下面每一个经历 ID 都必须至少有一个关键词。
2. 关键词必须是对应经历 content 中真实存在的连续原文。
3. 不得改写、缩写、补充或虚构。
4. 不得选择姓名、电话、邮箱或所在地。
5. 不选择个人概述中的内容。
6. 不选择公司名称、学校名称或项目标题。
7. 不要用 Python、MySQL 等普通技术词大量凑数。
8. 单个短语最长不超过 40 个字符。
9. 总数控制在 8～24 个。
10. 不要返回 HTML 或 Markdown。
11. 严格返回 JSON 对象。

返回要求：
1. 只返回一个合法 JSON 对象。
2. 顶层只能包含 keywords 字段。
3. keywords 必须是字符串数组。
4. 数组内容必须由你根据本次输入的简历自动判断。
5. 不得复制固定示例或使用占位符。

JSON Schema：

{{
  "type": "object",
  "additionalProperties": false,
  "required": ["keywords"],
  "properties": {{
    "keywords": {{
      "type": "array",
      "minItems": 1,
      "maxItems": 18,
      "items": {{
        "type": "string"
      }}
    }}
  }}
}}

必须逐项覆盖的经历：

{json.dumps(
    experience_targets,
    ensure_ascii=False,
    default=str,
)}
""".strip()

def build_highlight_retry_prompt(
    resume: Resume,
    missing_ids: list[str],
) -> str:
    """Ask AI to add highlights for uncovered entries."""

    missing_targets = [
        target
        for target in build_experience_targets(
            resume
        )
        if target["id"] in missing_ids
    ]

    return f"""
你上一次遗漏了以下简历经历。

请仅为下面每条经历选择 1～2 个值得加粗的原文短语。

要求：
1. 每个经历 ID 都必须覆盖。
2. 优先选择成果、数字、奖项、规模或关键贡献。
3. 关键词必须是 content 中连续存在的原文。
4. 不得改写或虚构。
5. 单个短语最长不超过 40 个字符。
6. 严格返回 JSON，不要返回解释。

返回要求：
1. 只返回一个合法 JSON 对象。
2. 顶层只能包含 keywords 字段。
3. keywords 必须是字符串数组。
4. 关键词必须由你根据下面遗漏的经历自动选择。
5. 不得返回解释、Markdown、占位符或固定示例。

JSON Schema：

{{
  "type": "object",
  "additionalProperties": false,
  "required": ["keywords"],
  "properties": {{
    "keywords": {{
      "type": "array",
      "minItems": 1,
      "maxItems": 18,
      "items": {{
        "type": "string"
      }}
    }}
  }}
}}

遗漏的经历：

{json.dumps(
    missing_targets,
    ensure_ascii=False,
    default=str,
)}
""".strip()


def extract_highlight_json(
    raw_response: str,
) -> dict:
    """Extract a JSON object from the model response."""

    cleaned_response = raw_response.strip()

    start_index = cleaned_response.find("{")
    end_index = cleaned_response.rfind("}")

    if start_index == -1 or end_index == -1:
        raise ResumeHighlightingError(
            "AI 重点词结果中没有找到有效 JSON"
        )

    try:
        result = json.loads(
            cleaned_response[
                start_index:end_index + 1
            ]
        )

    except json.JSONDecodeError as exc:
        raise ResumeHighlightingError(
            "AI 重点词结果不是有效 JSON"
        ) from exc

    if not isinstance(result, dict):
        raise ResumeHighlightingError(
            "AI 重点词结果必须是 JSON 对象"
        )

    return result


def build_searchable_resume_text(
    resume: Resume,
) -> str:
    """Build text used to verify that keywords really exist."""

    resume_data = {
        "target_position": resume.target_position,
        "summary": resume.summary,
        "skills": resume.skills,
        "education": resume.education,
        "work_experience": resume.work_experience,
        "project_experience": resume.project_experience,
    }

    return json.dumps(
        resume_data,
        ensure_ascii=False,
        default=str,
    )


def validate_highlight_keywords(
    result: ResumeHighlightResult,
    resume: Resume,
) -> ResumeHighlightResult:
    """Keep only exact, safe phrases from the original resume."""

    source_text = build_searchable_resume_text(
        resume
    )
    normalized_source = source_text.casefold()

    protected_values = [
        resume.full_name,
        resume.phone,
        resume.email,
        resume.location,
    ]

    normalized_protected_values = [
        str(value).strip().casefold()
        for value in protected_values
        if value
    ]

    valid_keywords = []
    seen_keywords = set()

    for keyword in result.keywords:
        normalized_keyword = keyword.strip()

        if not normalized_keyword:
            continue

        if len(normalized_keyword) > 40:
            continue

        if (
            normalized_keyword.isascii()
            and len(normalized_keyword) < 3
        ):
            continue

        keyword_identity = (
            normalized_keyword.casefold()
        )

        if keyword_identity not in normalized_source:
            continue

        contains_private_value = any(
            keyword_identity in private_value
            or private_value in keyword_identity
            for private_value
            in normalized_protected_values
        )

        if contains_private_value:
            continue

        if keyword_identity in seen_keywords:
            continue

        seen_keywords.add(keyword_identity)
        valid_keywords.append(normalized_keyword)

        if len(valid_keywords) >= 18:
            break

    if not valid_keywords:
        raise ResumeHighlightingError(
            "AI 没有返回可验证的重点词"
        )

    return ResumeHighlightResult(
        keywords=valid_keywords
    )


def parse_resume_highlight_response(
    raw_response: str,
    resume: Resume,
) -> ResumeHighlightResult:
    """Parse and verify the AI-selected highlights."""

    try:
        result = ResumeHighlightResult.model_validate(
            extract_highlight_json(raw_response)
        )

    except ValidationError as exc:
        raise ResumeHighlightingError(
            f"AI 重点词字段校验失败：{exc}"
        ) from exc

    return validate_highlight_keywords(
        result=result,
        resume=resume,
    )


async def generate_resume_highlights(
    resume: Resume,
    client: OpenAICompatibleClient,
) -> tuple[ResumeHighlightResult, str]:
    """Ask AI to select important resume phrases."""

    prompt = build_resume_highlight_prompt(
        resume
    )

    try:
        raw_response = await client.generate(
            prompt
        )

        result = parse_resume_highlight_response(
            raw_response=raw_response,
            resume=resume,
        )

        return result, raw_response

    except ResumeHighlightingError:
        raise

    except LLMClientError as exc:
        raise ResumeHighlightingError(
            "调用 AI 重点词识别失败："
            f"{exc.message}"
        ) from exc

    except Exception as exc:
        raise ResumeHighlightingError(
            "AI 重点词识别失败："
            f"{type(exc).__name__}: {exc}"
        ) from exc