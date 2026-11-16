from dataclasses import dataclass

from app.database.models import (
    ApplicationAnswerProfile,
    Resume,
)


SENSITIVE_OR_MANUAL_FIELDS = {
    "work_authorization",
    "sponsorship",
    "background_check",
    "non_compete",
    "declarations",
    "human_confirmation",
}


@dataclass(frozen=True)
class FillPlan:
    actions: list[dict]
    manual_fields: list[str]
    resume_file_url: str

    def to_payload(self) -> dict:
        return {
            "actions": self.actions,
            "manual_fields": self.manual_fields,
            "resume_file_url": self.resume_file_url,
        }


def build_fill_plan(
    resume: Resume,
    answers: list[ApplicationAnswerProfile],
    fields: list[dict],
) -> FillPlan:
    resume_file_url = f"/api/resumes/{resume.id}/pdf"
    values: dict[str, object] = {
        "full_name": resume.full_name,
        "email": resume.email,
        "phone": resume.phone,
        "location": resume.location,
    }
    values.update(
        {
            answer.field_key: answer.value_json
            for answer in answers
            if answer.auto_fill_allowed
        }
    )
    actions: list[dict] = []
    manual_fields: list[str] = []
    for field in fields:
        name = str(field.get("name") or "").strip()
        if not name:
            continue
        field_type = str(field.get("type") or "text").lower()
        required = bool(field.get("required"))

        if field_type == "file" or name == "resume":
            actions.append(
                {
                    "field_name": name,
                    "action_type": "file",
                    "file_url": resume_file_url,
                    "file_name": f"{resume.resume_name}.pdf",
                }
            )
            continue

        if name in SENSITIVE_OR_MANUAL_FIELDS:
            if required:
                manual_fields.append(name)
            continue

        value = values.get(name)
        if value is None or isinstance(value, (dict, list)):
            if required:
                manual_fields.append(name)
            continue

        actions.append(
            {
                "field_name": name,
                "action_type": (
                    "select" if field_type == "select" else "text"
                ),
                "value": value,
            }
        )

    return FillPlan(
        actions=actions,
        manual_fields=manual_fields,
        resume_file_url=resume_file_url,
    )
