"""AI visual reviewer for generated resume layouts."""

import json

from pydantic import ValidationError

from app.schemas.resume import (
    ResumeLayoutPlan,
    ResumeQualityMetrics,
    ResumeReviewResult,
)
from app.services.llm_client import (
    LLMClientError,
    OpenAICompatibleClient,
)


class ResumeLayoutReviewError(Exception):
    """Raised when a resume layout cannot be reviewed."""

    pass


def build_deterministic_failures(
    layout_plan: ResumeLayoutPlan,
    metrics: ResumeQualityMetrics,
) -> list[str]:
    """Build hard failures from objective PDF measurements."""

    failures = []

    if metrics.page_count > layout_plan.target_pages:
        failures.append(
            f"实际页数为 {metrics.page_count} 页，"
            f"超过目标 {layout_plan.target_pages} 页"
        )

    if metrics.has_blank_page:
        failures.append(
            "PDF 中存在空白页或近似空白页"
        )

    if metrics.has_horizontal_overflow:
        failures.append(
            "页面存在横向内容溢出"
        )

    if (
        metrics.minimum_font_size is not None
        and metrics.minimum_font_size < 8.5
    ):
        failures.append(
            "最小字号低于 8.5pt，"
            "可能影响阅读体验"
        )

    if (
        metrics.page_count > 1
        and metrics.last_page_usage_ratio is not None
        and metrics.last_page_usage_ratio < 0.3
    ):
        usage_percent = round(
            metrics.last_page_usage_ratio * 100,
            1,
        )

        failures.append(
            f"最后一页内容利用率只有 "
            f"{usage_percent}%"
        )

    if metrics.missing_required_fields:
        failures.append(
            "PDF 缺少必要字段："
            + "、".join(
                metrics.missing_required_fields
            )
        )

    return failures


def build_resume_review_prompt(
    layout_plan: ResumeLayoutPlan,
    metrics: ResumeQualityMetrics,
) -> str:
    """Build the visual review prompt."""

    plan_data = layout_plan.model_dump(
        exclude={"optimized_resume"}
    )

    return f"""
你是一名严格的中文技术岗位简历审核员。

你将收到简历 PDF 的页面截图。截图中的姓名、电话、
邮箱和所在地可能已经脱敏，这不属于排版错误。

请结合页面截图、排版方案和程序检测指标，审核简历质量。

重点检查：
1. 页面是否专业、整洁、层级清楚。
2. 是否存在大片无意义留白。
3. 标题是否与对应内容分离。
4. 中文和英文是否出现异常断行。
5. 行距、段距和字号是否易于阅读。
6. 项目、工作和教育经历是否容易扫描。
7. 技能标签是否过多、过密或喧宾夺主。
8. 日期、标题和正文是否对齐。
9. 是否适合 ATS 提取文本。
10. 是否为了控制页数而过度压缩。

程序检测指标：
{json.dumps(
    metrics.model_dump(),
    ensure_ascii=False,
)}

排版方案：
{json.dumps(
    plan_data,
    ensure_ascii=False,
)}

请严格返回以下 JSON 对象，不要返回 Markdown：

{{
  "passed": false,
  "score": 80,
  "visual_score": 80,
  "content_score": 80,
  "ats_score": 80,
  "hard_failures": [
    "必须修复的问题"
  ],
  "suggestions": [
    "可以直接交给排版设计师执行的修改建议"
  ],
  "review_summary": "简短总结"
}}

通过标准：
- 总评分不低于 85。
- 不存在硬性失败项。
- 页面数量符合目标。
- 最后一页不存在大面积异常留白。
- 最小字号不得低于 8.5pt。
""".strip()


def extract_review_json(
    raw_response: str,
) -> dict:
    """Extract a JSON object from the reviewer response."""

    cleaned_response = raw_response.strip()

    start_index = cleaned_response.find("{")
    end_index = cleaned_response.rfind("}")

    if start_index == -1 or end_index == -1:
        raise ResumeLayoutReviewError(
            "AI 审核结果中没有找到有效 JSON"
        )

    try:
        result = json.loads(
            cleaned_response[
                start_index:end_index + 1
            ]
        )

    except json.JSONDecodeError as exc:
        raise ResumeLayoutReviewError(
            "AI 审核结果不是有效 JSON"
        ) from exc

    if not isinstance(result, dict):
        raise ResumeLayoutReviewError(
            "AI 审核结果必须是 JSON 对象"
        )

    return result


def parse_resume_review_response(
    raw_response: str,
    layout_plan: ResumeLayoutPlan,
    metrics: ResumeQualityMetrics,
) -> ResumeReviewResult:
    """Validate the review and enforce deterministic failures."""

    try:
        review = ResumeReviewResult.model_validate(
            extract_review_json(raw_response)
        )

    except ValidationError as exc:
        raise ResumeLayoutReviewError(
            f"AI 审核结果字段校验失败：{exc}"
        ) from exc

    deterministic_failures = (
        build_deterministic_failures(
            layout_plan=layout_plan,
            metrics=metrics,
        )
    )

    combined_failures = list(
        dict.fromkeys(
            [
                *deterministic_failures,
                *review.hard_failures,
            ]
        )
    )

    passed = (
        review.passed
        and review.score >= 85
        and not combined_failures
    )

    score = review.score

    if combined_failures:
        score = min(score, 79)

    return review.model_copy(
        update={
            "passed": passed,
            "score": score,
            "hard_failures": combined_failures,
        }
    )


async def review_resume_layout(
    layout_plan: ResumeLayoutPlan,
    metrics: ResumeQualityMetrics,
    page_images: list[bytes],
    client: OpenAICompatibleClient,
    *,
    images_are_redacted: bool = False,
) -> tuple[ResumeReviewResult, str]:
    """Review a rendered resume using a vision-capable model."""

    if not images_are_redacted:
        raise ResumeLayoutReviewError(
            "禁止发送未经脱敏的简历页面截图"
        )

    if not page_images:
        raise ResumeLayoutReviewError(
            "没有可供审核的简历页面截图"
        )

    prompt = build_resume_review_prompt(
        layout_plan=layout_plan,
        metrics=metrics,
    )

    try:
        raw_response = (
            await client.generate_with_images(
                prompt=prompt,
                images=page_images,
            )
        )

        review = parse_resume_review_response(
            raw_response=raw_response,
            layout_plan=layout_plan,
            metrics=metrics,
        )

        return review, raw_response

    except ResumeLayoutReviewError:
        raise

    except LLMClientError as exc:
        raise ResumeLayoutReviewError(
            f"调用视觉审核模型失败：{exc.message}"
        ) from exc

    except Exception as exc:
        raise ResumeLayoutReviewError(
            "AI 简历审核过程中发生错误"
        ) from exc