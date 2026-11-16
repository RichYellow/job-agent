import os
from pathlib import Path

from dotenv import dotenv_values


ENV_FILE_PATH = Path(".env")
DEFAULT_MODEL_API_KEY_ENV = "LLM_API_KEY"
DYNAMIC_MODEL_API_KEY_PREFIX = "JOBPILOT_MODEL_KEY_"


def read_env_value(env_name: str) -> str:
    """Read one local environment value without logging it."""

    process_value = os.environ.get(env_name)
    if process_value:
        return process_value
    if not ENV_FILE_PATH.exists():
        return ""
    values = dotenv_values(ENV_FILE_PATH)
    return str(values.get(env_name) or "")


def save_model_api_key(env_name: str, api_key: str) -> None:
    """Persist one model API key locally under a dedicated env name."""

    if (
        not env_name
        or not env_name.replace("_", "").isalnum()
        or "\n" in env_name
        or "\r" in env_name
    ):
        raise ValueError("API Key 环境变量名无效")
    if not api_key or "\n" in api_key or "\r" in api_key:
        raise ValueError("API Key 格式无效")

    lines = []
    if ENV_FILE_PATH.exists():
        lines = ENV_FILE_PATH.read_text(encoding="utf-8").splitlines()

    escaped = api_key.replace("\\", "\\\\").replace('"', '\\"')
    new_line = f'{env_name}="{escaped}"'
    replaced = False
    for index, line in enumerate(lines):
        if line.strip().startswith(f"{env_name}="):
            lines[index] = new_line
            replaced = True
            break
    if not replaced:
        lines.append(new_line)

    temp_path = ENV_FILE_PATH.with_suffix(".env.tmp")
    temp_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    temp_path.replace(ENV_FILE_PATH)
    os.environ[env_name] = api_key


def delete_model_api_key(env_name: str) -> None:
    """Remove a generated model key from the local env file."""

    if not env_name.startswith(DYNAMIC_MODEL_API_KEY_PREFIX):
        return
    if not ENV_FILE_PATH.exists():
        return
    lines = ENV_FILE_PATH.read_text(encoding="utf-8").splitlines()
    retained = [
        line
        for line in lines
        if not line.strip().startswith(f"{env_name}=")
    ]
    if retained != lines:
        temp_path = ENV_FILE_PATH.with_suffix(".env.tmp")
        temp_path.write_text("\n".join(retained) + "\n", encoding="utf-8")
        temp_path.replace(ENV_FILE_PATH)
    os.environ.pop(env_name, None)


def save_llm_api_key(api_key: str) -> None:
    """Persist the legacy default API key locally."""

    save_model_api_key(DEFAULT_MODEL_API_KEY_ENV, api_key)
