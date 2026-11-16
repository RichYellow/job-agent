from app.services.browser_session import (
    BrowserSessionManager,
    browser_session_manager,
)


def get_browser_session_manager() -> BrowserSessionManager:
    return browser_session_manager
