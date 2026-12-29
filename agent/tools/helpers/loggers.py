import os
import json
from datetime import datetime

BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
BAIKAL_LOGS_DIR = os.path.join(BASE_DIR, "logs_baikal")
SYSTEM_LOGS_DIR = os.path.join(BASE_DIR, "logs_system")

def _append_jsonl(filepath: str, record: dict) -> None:
    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    with open(filepath, "a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")

def log_baikal(category: str, endpoint: str, request_data: dict, response_data: dict, session_tag: str = "000_1") -> None:
    """
    Пишет раздельные логи API Байкал Сервис с точностью до секунды:
    category: 'calculate' | 'orders' | 'statuses'
    """
    filepath = os.path.join(BAIKAL_LOGS_DIR, f"{category}.jsonl")
    _append_jsonl(filepath, {
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "session_tag": session_tag,
        "endpoint": endpoint,
        "request": request_data,
        "response": response_data,
    })

def log_agent_thought(
    operator_id: str,
    session_num: int,
    masked_input: str,
    called_tools: list,
    reply: str,
    tokens_used: int,
) -> None:
    """Пишет лог мыслей и действий ИИ в logs_system/<operator_id>_<YYYY-MM-DD>_<session_num>_ai_mind.jsonl."""
    now = datetime.now()
    today = now.strftime("%Y-%m-%d")
    filepath = os.path.join(SYSTEM_LOGS_DIR, f"{operator_id}_{today}_{session_num}_ai_mind.jsonl")
    _append_jsonl(filepath, {
        "timestamp": now.strftime("%Y-%m-%d %H:%M:%S"),
        "operator_id": operator_id,
        "session_num": session_num,
        "masked_input": masked_input,
        "called_tools": called_tools,
        "reply": reply,
        "tokens_used": tokens_used,
    })

def log_system_error(operator_id: str, session_num: int, module_name: str, error_text: str) -> None:
    """Пишет системные ошибки в logs_system/errors.jsonl."""
    filepath = os.path.join(SYSTEM_LOGS_DIR, "errors.jsonl")
    _append_jsonl(filepath, {
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "operator_id": operator_id,
        "session_num": session_num,
        "module": module_name,
        "error": error_text,
    })
