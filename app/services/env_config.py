import os
from pathlib import Path


ENV_FILE_PATH = Path(".env")


def save_llm_api_key(api_key: str) -> None:
    """Persist the API key locally without returning or logging it."""

    if not api_key or "\n" in api_key or "\r" in api_key:
        raise ValueError("API Key 格式无效")

    lines = []
    if ENV_FILE_PATH.exists():
        lines = ENV_FILE_PATH.read_text(encoding="utf-8").splitlines()

    escaped = api_key.replace("\\", "\\\\").replace('"', '\\"')
    new_line = f'LLM_API_KEY="{escaped}"'
    replaced = False
    for index, line in enumerate(lines):
        if line.strip().startswith("LLM_API_KEY="):
            lines[index] = new_line
            replaced = True
            break
    if not replaced:
        lines.append(new_line)

    temp_path = ENV_FILE_PATH.with_suffix(".env.tmp")
    temp_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    temp_path.replace(ENV_FILE_PATH)
    os.environ["LLM_API_KEY"] = api_key
