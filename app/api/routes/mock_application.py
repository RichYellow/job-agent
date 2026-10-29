from pathlib import Path

from fastapi import APIRouter, File, Form, HTTPException, UploadFile


router = APIRouter(
    prefix="/api/mock-application",
    tags=["mock-application"],
)

MAX_MOCK_RESUME_SIZE = 5 * 1024 * 1024


@router.post("/submit")
async def submit_mock_application(
    full_name: str = Form(min_length=1, max_length=100),
    email: str = Form(min_length=3, max_length=320),
    phone: str = Form(min_length=3, max_length=50),
    location: str = Form(min_length=1, max_length=100),
    work_authorization: str = Form(),
    sponsorship: str = Form(),
    motivation: str = Form(min_length=10, max_length=2000),
    human_confirmation: bool = Form(),
    resume: UploadFile = File(),
) -> dict:
    if not human_confirmation:
        raise HTTPException(
            status_code=400,
            detail="请先完成人工验证占位步骤",
        )

    extension = Path(resume.filename or "").suffix.lower()
    if extension not in {".pdf", ".docx"}:
        raise HTTPException(
            status_code=400,
            detail="模拟站点仅接受 PDF 或 DOCX 简历",
        )

    try:
        content = await resume.read(MAX_MOCK_RESUME_SIZE + 1)
    finally:
        await resume.close()

    if not content or len(content) > MAX_MOCK_RESUME_SIZE:
        raise HTTPException(
            status_code=400,
            detail="简历文件必须存在且不超过 5 MB",
        )

    return {
        "submitted": True,
        "message": "模拟申请提交成功",
        "candidate": full_name,
        "email": email,
        "phone": phone,
        "location": location,
        "work_authorization": work_authorization,
        "sponsorship": sponsorship,
        "motivation_length": len(motivation),
        "resume_filename": resume.filename,
    }
