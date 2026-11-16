"""Backward-compatible facade for browser automation services."""

from app.services.browser_errors import BrowserAutomationError
from app.services.browser_event_handler import handle_browser_event
from app.services.browser_fill_plan import FillPlan, build_fill_plan
from app.services.browser_targeting import boss_page_identity
from app.services.browser_task_actions import (
    confirm_universal_job_for_task,
    create_current_job_model_client,
    fill_message_for_task,
    generate_message_for_task,
    retry_universal_collection_for_task,
    start_semi_auto_task,
)


__all__ = [
    "BrowserAutomationError",
    "FillPlan",
    "boss_page_identity",
    "build_fill_plan",
    "confirm_universal_job_for_task",
    "create_current_job_model_client",
    "fill_message_for_task",
    "generate_message_for_task",
    "handle_browser_event",
    "retry_universal_collection_for_task",
    "start_semi_auto_task",
]
