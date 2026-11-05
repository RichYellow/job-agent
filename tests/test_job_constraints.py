import pytest
from pydantic import ValidationError

from app.schemas.automation_task import AutomationConstraints
from app.schemas.job_constraint import JobConstraintCandidate


def test_constraints_default_to_seventy_and_reject_invalid_thresholds():
    assert AutomationConstraints().match_threshold == 70

    with pytest.raises(ValidationError):
        AutomationConstraints(match_threshold=-1)

    with pytest.raises(ValidationError):
        AutomationConstraints(match_threshold=101)


def make_candidate(**changes) -> JobConstraintCandidate:
    values = {
        "title": "Python 自动化开发工程师",
        "company": "示例科技有限公司",
        "location": "杭州",
        "salary_min": 15,
        "salary_max": 22,
        "experience_level": "1-3年",
        "education_level": "本科",
        "employment_type": "全职",
    }
    values.update(changes)
    return JobConstraintCandidate(**values)


@pytest.mark.parametrize(
    ("candidate_changes", "constraint_changes", "failed_key"),
    [
        ({}, {"include_keywords": ["Java"]}, "include_keywords"),
        ({}, {"exclude_keywords": ["自动化"]}, "exclude_keywords"),
        ({}, {"locations": ["成都"]}, "location"),
        ({}, {"salary_min": 25}, "salary"),
        ({}, {"experience_levels": ["应届"]}, "experience_level"),
        ({}, {"education_levels": ["大专"]}, "education_level"),
        ({}, {"company_blacklist": ["示例科技"]}, "company"),
    ],
)
def test_configured_hard_constraint_failure_is_explained(
    candidate_changes,
    constraint_changes,
    failed_key,
):
    from app.services.job_constraints import evaluate_job_constraints

    result = evaluate_job_constraints(
        make_candidate(**candidate_changes),
        AutomationConstraints(**constraint_changes),
    )

    assert result.passed is False
    assert result.needs_confirmation is False
    assert [check.key for check in result.checks if check.status == "fail"] == [
        failed_key
    ]
    assert len(result.fail_reasons) == 1


def test_unconfigured_constraints_do_not_create_checks():
    from app.services.job_constraints import evaluate_job_constraints

    result = evaluate_job_constraints(
        make_candidate(),
        AutomationConstraints(),
    )

    assert result.passed is True
    assert result.needs_confirmation is False
    assert result.checks == []


@pytest.mark.parametrize(
    ("candidate_changes", "constraint_changes", "unknown_key"),
    [
        ({"location": None}, {"locations": ["杭州"]}, "location"),
        ({"salary_min": None, "salary_max": None}, {"salary_min": 10}, "salary"),
        (
            {"experience_level": None},
            {"experience_levels": ["1-3年"]},
            "experience_level",
        ),
        (
            {"education_level": None},
            {"education_levels": ["本科"]},
            "education_level",
        ),
    ],
)
def test_required_missing_job_fields_need_confirmation(
    candidate_changes,
    constraint_changes,
    unknown_key,
):
    from app.services.job_constraints import evaluate_job_constraints

    result = evaluate_job_constraints(
        make_candidate(**candidate_changes),
        AutomationConstraints(**constraint_changes),
    )

    assert result.passed is False
    assert result.needs_confirmation is True
    assert [
        check.key for check in result.checks if check.status == "unknown"
    ] == [unknown_key]
    assert len(result.unknown_reasons) == 1


@pytest.mark.parametrize(
    ("field_name", "constraint_changes"),
    [
        ("experience_level", {"experience_levels": ["1-3年"]}),
        ("education_level", {"education_levels": ["本科"]}),
    ],
)
def test_unrecognized_levels_need_confirmation(field_name, constraint_changes):
    from app.services.job_constraints import evaluate_job_constraints

    result = evaluate_job_constraints(
        make_candidate(**{field_name: "自定义等级"}),
        AutomationConstraints(**constraint_changes),
    )

    assert result.needs_confirmation is True
    assert result.checks[0].status == "unknown"
