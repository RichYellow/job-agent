"""AI-assisted resume content and layout planning."""

import json

from pydantic import ValidationError

from app.database.models import Resume
from app.schemas.resume import (
    ResumeLayoutPlan,
    ResumeReviewResult,
)
from app.services.llm_client import (
    LLMClientError,
    OpenAICompatibleClient,
)


class ResumeLayoutDesignError(Exception):
    """Raised when the AI cannot produce a valid layout plan."""

    pass


def build_resume_layout_prompt(
    resume: Resume,
    previous_plan: ResumeLayoutPlan | None = None,
    review: ResumeReviewResult | None = None,
) -> str:
    """Build the prompt used by the resume layout designer."""

    resume_data = {
        "target_position": resume.target_position,
        "summary": resume.summary,
        "skills": resume.skills,
        "education": resume.education,
        "work_experience": resume.work_experience,
        "project_experience": resume.project_experience,
    }

    revision_context = ""

    if previous_plan is not None and review is not None:
        revision_context = f"""
上一轮排版方案：
{json.dumps(
    previous_plan.model_dump(
        exclude={"optimized_resume"}
    ),
    ensure_ascii=False,
    default=str,
)}

上一轮审核结果：
{json.dumps(
    review.model_dump(),
    ensure_ascii=False,
    default=str,
)}

请根据审核意见修改排版策略和简历表达。
不要机械删除重要内容，也不要缩小到难以阅读的字号。
""".strip()

    return f"""
你是一名专业的技术岗位简历设计师。

你的任务是根据候选人的真实简历生成结构化排版方案，
目标是得到内容清晰、美观、适合 ATS 解析的 1～2 页简历。

真实性规则：
1. 只能整理、改写、压缩和重新排序已有信息。
2. 不得虚构技能、学历、公司、项目、奖项或工作成果。
3. 不得新增原简历中不存在的数字、比例或性能指标。
4. 必须保留重要教育、工作和项目经历。
5. 可以精简重复、冗长或与目标岗位关联较弱的表达。
6. 不要生成 HTML、Markdown 或解释文字。
7. 严格返回一个 JSON 对象。

排版规则：
1. 优先将内容精炼排布为黄金 1 页；仅当工作与项目经历非常丰富时采用 2 页。
2. 页面过长时，优先压缩重复描述和段落间距。
3. 不得通过小于允许范围的字号强行塞入页面。
4. 项目按照与目标岗位的相关程度排序。
5. 技能需要去重，并优先展示岗位相关技能。
6. section_order 只能使用：
   summary、skills、education、
   work_experience、project_experience。
7. template 只能是：
   professional（经典专业单栏）、modern（现代商务左竖条）、minimal（极简黑白网格）。
8. density 只能是：
   compact、standard、comfortable。
9. font_scale 范围为 0.85～1.05。
10. spacing_scale 范围为 0.75～1.15。

必须返回以下结构：

{{
  "template": "professional",
  "density": "standard",
  "target_pages": 1,
  "section_order": [
    "education",
    "work_experience",
    "project_experience",
    "skills",
    "summary"
  ],
  "font_scale": 1.0,
  "spacing_scale": 1.0,
  "highlighted_project_indexes": [0],
  "optimized_resume": {{
    "resume_name": "由系统回填",
    "full_name": "由系统回填",
    "phone": null,
    "email": null,
    "location": null,
    "target_position": null,
    "summary": "优化后的概述",
    "skills": ["技能"],
    "education": [],
    "work_experience": [],
    "project_experience": [],
    "raw_text": null,
    "is_default": false
  }},
  "design_notes": [
    "说明采用该排版策略的原因"
  ]
}}

原始简历：
{json.dumps(
    resume_data,
    ensure_ascii=False,
    default=str,
)}

{revision_context}
""".strip()


def extract_json_object(raw_response: str) -> dict:
    """Extract one JSON object from a model response."""

    cleaned_response = raw_response.strip()

    start_index = cleaned_response.find("{")
    end_index = cleaned_response.rfind("}")

    if start_index == -1 or end_index == -1:
        raise ResumeLayoutDesignError(
            "AI 排版结果中没有找到有效 JSON"
        )

    json_text = cleaned_response[
        start_index:end_index + 1
    ]

    try:
        result = json.loads(json_text)

    except json.JSONDecodeError as exc:
        raise ResumeLayoutDesignError(
            "AI 排版结果不是有效 JSON"
        ) from exc

    if not isinstance(result, dict):
        raise ResumeLayoutDesignError(
            "AI 排版结果必须是 JSON 对象"
        )

    return result


def parse_resume_layout_response(
    raw_response: str,
    resume: Resume,
) -> ResumeLayoutPlan:
    """Validate the model result and restore protected local fields."""

    result = extract_json_object(raw_response)

    optimized_resume = result.get(
        "optimized_resume"
    )

    if not isinstance(optimized_resume, dict):
        optimized_resume = {}

    # 个人信息只从本地数据库回填，不能采用模型生成值。
    optimized_resume.update(
        {
            "resume_name": resume.resume_name,
            "full_name": resume.full_name,
            "phone": resume.phone,
            "email": resume.email,
            "location": resume.location,
            "target_position": resume.target_position,
            "raw_text": resume.raw_text,
            "layout_settings": resume.layout_settings,
            "is_default": False,
        }
    )

    result["optimized_resume"] = optimized_resume

    try:
        return ResumeLayoutPlan.model_validate(
            result
        )

    except ValidationError as exc:
        raise ResumeLayoutDesignError(
            f"AI 排版结果字段校验失败：{exc}"
        ) from exc


async def design_resume_layout(
    resume: Resume,
    client: OpenAICompatibleClient,
    previous_plan: ResumeLayoutPlan | None = None,
    review: ResumeReviewResult | None = None,
) -> tuple[ResumeLayoutPlan, str]:
    """Generate or revise a structured resume layout plan."""

    prompt = build_resume_layout_prompt(
        resume=resume,
        previous_plan=previous_plan,
        review=review,
    )

    try:
        raw_response = await client.generate(
            prompt
        )

        layout_plan = parse_resume_layout_response(
            raw_response=raw_response,
            resume=resume,
        )

        return layout_plan, raw_response

    except ResumeLayoutDesignError:
        raise

    except LLMClientError as exc:
        raise ResumeLayoutDesignError(
            "调用 AI 简历排版设计师失败："
            f"{exc.message}"
        ) from exc

    except Exception as exc:
        raise ResumeLayoutDesignError(
            "调用 AI 简历排版设计师失败："
            f"{type(exc).__name__}: {exc}"
        ) from exc