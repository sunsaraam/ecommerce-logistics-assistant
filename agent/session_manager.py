import os
import json
from datetime import datetime

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CHATS_DIR = os.path.join(BASE_DIR, "logs_chats")

class SessionManager:
    """
    Управляет сеансами переписки в logs_chats/<operator_id>_<YYYY-MM-DD>_<session_num>_chat.json.
    В полночь начинается новая дата (session_num = 1), а при перезапуске за тот же день номер сессии увеличивается.
    """

    def __init__(self, chats_dir: str = CHATS_DIR):
        self.chats_dir = chats_dir
        os.makedirs(self.chats_dir, exist_ok=True)

    def get_next_session_num(self, operator_id: str = "000") -> int:
        """Определяет номер новой сессии за сегодняшнюю дату (1, 2, 3...)."""
        today = datetime.now().strftime("%Y-%m-%d")
        prefix = f"{operator_id}_{today}_"
        nums = [0]
        for fname in os.listdir(self.chats_dir):
            if fname.startswith(prefix) and fname.endswith("_chat.json"):
                middle = fname[len(prefix):-len("_chat.json")]
                if middle.isdigit():
                    nums.append(int(middle))
        return max(nums) + 1

    def _session_path(self, operator_id: str, session_num: int) -> str:
        today = datetime.now().strftime("%Y-%m-%d")
        return os.path.join(self.chats_dir, f"{operator_id}_{today}_{session_num}_chat.json")

    def get_active_messages(self, operator_id: str = "000", session_num: int = 1) -> list[dict]:
        """Возвращает сообщения текущей сессии за сегодняшние сутки."""
        path = self._session_path(operator_id, session_num)
        if not os.path.exists(path):
            return []
        with open(path, "r", encoding="utf-8") as f:
            record = json.load(f)
        return record.get("messages", [])

    def save_active_messages(self, operator_id: str, session_num: int, messages: list[dict]) -> None:
        """Сохраняет переписку в зеркальный файл <operator_id>_<YYYY-MM-DD>_<session_num>_chat.json."""
        now = datetime.now()
        path = self._session_path(operator_id, session_num)
        record = {
            "operator_id": operator_id,
            "date": now.strftime("%Y-%m-%d"),
            "session_num": session_num,
            "updated_at": now.strftime("%Y-%m-%d %H:%M:%S"),
            "messages": messages,
        }
        with open(path, "w", encoding="utf-8") as f:
            json.dump(record, f, ensure_ascii=False, indent=2)
