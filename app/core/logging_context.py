import logging
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Iterator


request_id_context: ContextVar[str] = ContextVar(
    "request_id",
    default="-",
)
task_id_context: ContextVar[str] = ContextVar(
    "task_id",
    default="-",
)
protocol_message_id_context: ContextVar[str] = ContextVar(
    "protocol_message_id",
    default="-",
)
_logging_configured = False


class LogContextFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = request_id_context.get()
        record.task_id = task_id_context.get()
        record.protocol_message_id = protocol_message_id_context.get()
        return True


@contextmanager
def bind_log_context(
    *,
    request_id: str | None = None,
    task_id: int | str | None = None,
    protocol_message_id: str | None = None,
) -> Iterator[None]:
    tokens = []
    if request_id is not None:
        tokens.append(
            (request_id_context, request_id_context.set(request_id))
        )
    if task_id is not None:
        tokens.append((task_id_context, task_id_context.set(str(task_id))))
    if protocol_message_id is not None:
        tokens.append(
            (
                protocol_message_id_context,
                protocol_message_id_context.set(protocol_message_id),
            )
        )
    try:
        yield
    finally:
        for variable, token in reversed(tokens):
            variable.reset(token)


def configure_logging() -> None:
    global _logging_configured
    if _logging_configured:
        return

    app_logger = logging.getLogger("app")
    handler = logging.StreamHandler()
    handler.addFilter(LogContextFilter())
    handler.setFormatter(
        logging.Formatter(
            "%(asctime)s %(levelname)s %(name)s "
            "request_id=%(request_id)s task_id=%(task_id)s "
            "message_id=%(protocol_message_id)s %(message)s"
        )
    )
    app_logger.handlers.clear()
    app_logger.addHandler(handler)
    app_logger.setLevel(logging.INFO)
    app_logger.propagate = False
    _logging_configured = True
