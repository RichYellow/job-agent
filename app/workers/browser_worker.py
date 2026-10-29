import argparse
import asyncio
from collections.abc import Awaitable, Callable
from urllib.parse import urlparse

from playwright.async_api import async_playwright
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.session import AsyncSessionLocal
from app.repositories.automation_task import (
    append_automation_task_event,
    get_automation_task_by_id,
    transition_automation_task,
)


class BrowserWorkerError(Exception):
    """Raised when a browser task cannot be inspected safely."""


PageInspector = Callable[[str, bool], Awaitable[list[dict]]]


def validate_worker_target_url(target_url: str | None) -> str:
    if not target_url:
        raise BrowserWorkerError("任务缺少目标地址")
    parsed = urlparse(target_url)
    if (
        parsed.scheme != "http"
        or parsed.hostname not in {"127.0.0.1", "localhost"}
        or parsed.path != "/ui/mock-application"
    ):
        raise BrowserWorkerError(
            "当前 Worker 仅允许访问本地模拟申请页面"
        )
    return target_url


async def inspect_mock_application_page(
    target_url: str,
    headless: bool,
) -> list[dict]:
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(
            channel="msedge",
            headless=headless,
        )
        try:
            page = await browser.new_page()
            response = await page.goto(
                target_url,
                wait_until="domcontentloaded",
                timeout=30_000,
            )
            if response is None or not response.ok:
                raise BrowserWorkerError("模拟申请页面加载失败")

            fields = await page.locator(
                "input, select, textarea"
            ).evaluate_all(
                """
                (elements) => elements.map((element) => ({
                    tag: element.tagName.toLowerCase(),
                    type: element.type || element.tagName.toLowerCase(),
                    name: element.name || "",
                    label: element.labels?.[0]?.innerText?.trim() ||
                        element.getAttribute("aria-label") || "",
                    required: Boolean(element.required),
                    options: element.tagName === "SELECT"
                        ? Array.from(element.options).map((option) => ({
                            value: option.value,
                            label: option.textContent.trim(),
                        }))
                        : [],
                }))
                """
            )
            return fields
        finally:
            await browser.close()


async def process_browser_task(
    session: AsyncSession,
    task_id: int,
    *,
    inspector: PageInspector = inspect_mock_application_page,
    headless: bool = False,
) -> None:
    task = await get_automation_task_by_id(session, task_id)
    if task is None:
        raise BrowserWorkerError("自动化任务不存在")
    if task.status != "running":
        raise BrowserWorkerError("任务必须处于 running 状态")

    target_url = validate_worker_target_url(task.target_url)
    await append_automation_task_event(
        session,
        task.id,
        "navigation_started",
        "Browser Worker 正在打开模拟申请页面",
        {"url": target_url},
    )

    try:
        fields = await inspector(target_url, headless)
        await append_automation_task_event(
            session,
            task.id,
            "form_inspected",
            f"识别到 {len(fields)} 个表单字段",
            {"url": target_url, "fields": fields},
        )
        await transition_automation_task(
            session=session,
            task=task,
            new_status="waiting_user",
            current_step="inspect_form",
            waiting_reason="form_ready",
            error_code=None,
            message="表单识别完成，等待用户确认",
        )
    except Exception as exc:
        await append_automation_task_event(
            session,
            task.id,
            "worker_failed",
            "Browser Worker 执行失败",
            {"error_type": type(exc).__name__},
        )
        await transition_automation_task(
            session=session,
            task=task,
            new_status="failed",
            current_step="inspect_form",
            waiting_reason=None,
            error_code="browser_worker_error",
            message=str(exc),
        )
        raise BrowserWorkerError(str(exc)) from exc


async def run_browser_worker(task_id: int, headless: bool) -> None:
    async with AsyncSessionLocal() as session:
        await process_browser_task(
            session,
            task_id,
            headless=headless,
        )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--task-id", type=int, required=True)
    parser.add_argument("--headless", action="store_true")
    args = parser.parse_args()
    asyncio.run(run_browser_worker(args.task_id, args.headless))


if __name__ == "__main__":
    main()
