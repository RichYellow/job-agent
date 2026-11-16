from collections.abc import Iterable

from app.schemas.automation_task import AutomationConstraints
from app.schemas.job_constraint import (
    ConstraintCheck,
    ConstraintStatus,
    JobConstraintCandidate,
    JobConstraintEvaluation,
)


EXPERIENCE_LEVELS = {
    "应届",
    "经验不限",
    "1年以内",
    "1-3年",
    "3-5年",
    "5-10年",
    "10年以上",
}
EDUCATION_LEVELS = {
    "不限",
    "初中及以下",
    "中专",
    "高中",
    "大专",
    "本科",
    "硕士",
    "博士",
}


def _normalize(value: str) -> str:
    return "".join(value.casefold().strip().split())


def _expected(values: Iterable[str]) -> str:
    return "、".join(str(value).strip() for value in values if str(value).strip())


def _check(
    key: str,
    status: ConstraintStatus,
    expected: str | None,
    actual: str | None,
    reason: str,
) -> ConstraintCheck:
    return ConstraintCheck(
        key=key,
        status=status,
        expected=expected,
        actual=actual,
        reason=reason,
    )


def _level_check(
    *,
    key: str,
    actual: str | None,
    allowed: list[str],
    known: set[str],
) -> ConstraintCheck:
    expected = _expected(allowed)
    if not actual:
        return _check(key, "unknown", expected, None, f"岗位{key}信息缺失")
    if actual not in known:
        return _check(key, "unknown", expected, actual, f"岗位{key}无法可靠识别")
    if actual in {"经验不限", "不限"} or actual in allowed:
        return _check(key, "pass", expected, actual, f"岗位{key}符合约束")
    return _check(key, "fail", expected, actual, f"岗位{key}不在允许范围")


def evaluate_job_constraints(
    candidate: JobConstraintCandidate,
    constraints: AutomationConstraints,
) -> JobConstraintEvaluation:
    checks: list[ConstraintCheck] = []
    title = _normalize(candidate.title)

    include_keywords = [
        _normalize(value) for value in constraints.include_keywords if value.strip()
    ]
    if include_keywords:
        matched = any(value in title for value in include_keywords)
        checks.append(
            _check(
                "include_keywords",
                "pass" if matched else "fail",
                _expected(constraints.include_keywords),
                candidate.title,
                "岗位标题命中目标关键词" if matched else "岗位标题未命中目标关键词",
            )
        )

    exclude_keywords = [
        _normalize(value) for value in constraints.exclude_keywords if value.strip()
    ]
    if exclude_keywords:
        blocked = any(value in title for value in exclude_keywords)
        checks.append(
            _check(
                "exclude_keywords",
                "fail" if blocked else "pass",
                _expected(constraints.exclude_keywords),
                candidate.title,
                "岗位标题命中排除关键词" if blocked else "岗位标题未命中排除关键词",
            )
        )

    locations = [_normalize(value) for value in constraints.locations if value.strip()]
    if locations:
        if not candidate.location:
            checks.append(_check("location", "unknown", _expected(constraints.locations), None, "岗位城市信息缺失"))
        else:
            actual_location = _normalize(candidate.location)
            matched = any(value in actual_location for value in locations)
            checks.append(
                _check(
                    "location",
                    "pass" if matched else "fail",
                    _expected(constraints.locations),
                    candidate.location,
                    "岗位城市符合约束" if matched else "岗位城市不在允许范围",
                )
            )

    if constraints.salary_min is not None or constraints.salary_max is not None:
        if candidate.salary_min is None and candidate.salary_max is None:
            checks.append(
                _check(
                    "salary",
                    "unknown",
                    f"{constraints.salary_min or 0}-{constraints.salary_max or '不限'}",
                    None,
                    "岗位薪资信息缺失",
                )
            )
        else:
            below_minimum = (
                constraints.salary_min is not None
                and (candidate.salary_max or candidate.salary_min or 0) < constraints.salary_min
            )
            above_maximum = (
                constraints.salary_max is not None
                and (candidate.salary_min or candidate.salary_max or 0) > constraints.salary_max
            )
            passed = not below_minimum and not above_maximum
            checks.append(
                _check(
                    "salary",
                    "pass" if passed else "fail",
                    f"{constraints.salary_min or 0}-{constraints.salary_max or '不限'}",
                    f"{candidate.salary_min or '?'}-{candidate.salary_max or '?'}",
                    "岗位薪资符合约束" if passed else "岗位薪资不在允许范围",
                )
            )

    if constraints.experience_levels:
        checks.append(
            _level_check(
                key="experience_level",
                actual=candidate.experience_level,
                allowed=constraints.experience_levels,
                known=EXPERIENCE_LEVELS,
            )
        )

    if constraints.education_levels:
        checks.append(
            _level_check(
                key="education_level",
                actual=candidate.education_level,
                allowed=constraints.education_levels,
                known=EDUCATION_LEVELS,
            )
        )

    if constraints.employment_types:
        if not candidate.employment_type:
            checks.append(
                _check(
                    "employment_type",
                    "unknown",
                    _expected(constraints.employment_types),
                    None,
                    "岗位类型信息缺失",
                )
            )
        else:
            allowed = {_normalize(value) for value in constraints.employment_types}
            matched = _normalize(candidate.employment_type) in allowed
            checks.append(
                _check(
                    "employment_type",
                    "pass" if matched else "fail",
                    _expected(constraints.employment_types),
                    candidate.employment_type,
                    "岗位类型符合约束" if matched else "岗位类型不在允许范围",
                )
            )

    blacklist = [
        _normalize(value) for value in constraints.company_blacklist if value.strip()
    ]
    if blacklist:
        company = _normalize(candidate.company)
        blocked = any(value in company for value in blacklist)
        checks.append(
            _check(
                "company",
                "fail" if blocked else "pass",
                _expected(constraints.company_blacklist),
                candidate.company,
                "公司命中黑名单" if blocked else "公司未命中黑名单",
            )
        )

    fail_reasons = [check.reason for check in checks if check.status == "fail"]
    unknown_reasons = [
        check.reason for check in checks if check.status == "unknown"
    ]
    return JobConstraintEvaluation(
        passed=not fail_reasons and not unknown_reasons,
        needs_confirmation=bool(unknown_reasons),
        checks=checks,
        fail_reasons=fail_reasons,
        unknown_reasons=unknown_reasons,
    )
