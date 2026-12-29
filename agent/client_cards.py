import os
import json
from datetime import datetime, timedelta

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PENDING_DIR = os.path.join(BASE_DIR, "data", "clients_pending")
REGISTRY_FILE = os.path.join(BASE_DIR, "data", "delivery_registry.json")
RETENTION_DAYS = 30

# Единый шаблон полей (одинаковый для черновиков и итогового реестра — готов под SQL)
EMPTY_CARD_TEMPLATE = {
    "id": None,
    "status": "calculated",
    "created_at": None,
    "updated_at": None,
    "session_id": None,
    "order_number": None,
    "order_1c": None,
    "carrier": "Байкал Сервис",
    "tracking_number": None,
    "legal_form": None,
    "company_name": None,
    "inn": None,
    "kpp": None,
    "last_name": None,
    "first_name": None,
    "middle_name": None,
    "phone": None,
    "door_model": None,
    "door_height_mm": None,
    "door_width_mm": None,
    "opening": None,
    "quantity": 1,
    "length_cm": 220,
    "width_cm": 120,
    "height_cm": 20,
    "weight_kg": 95,
    "hard_crating": True,
    "paid_delivery_rub": 0.0,
    "actual_delivery_rub": 0.0,
    "shipment_date": None,
    "arrival_terminal_date": None,
    "free_storage_until": None,
    "actual_delivered_date": None,
    "region": None,
    "city": None,
    "street": None,
    "house": None,
    "delivery_to_door": True,
    "logist_notes": None,
}

class ClientCardStore:
    """Управляет неотправленными карточками в data/clients_pending/<6-значный_ID>_<YYYY-MM-DD_HH-MM>.json."""

    def __init__(self, pending_dir: str = PENDING_DIR):
        self.pending_dir = pending_dir
        os.makedirs(self.pending_dir, exist_ok=True)
        self._cleanup_expired()

    def _cleanup_expired(self) -> None:
        cutoff = datetime.now() - timedelta(days=RETENTION_DAYS)
        for fname in os.listdir(self.pending_dir):
            if not fname.endswith(".json"):
                continue
            fpath = os.path.join(self.pending_dir, fname)
            try:
                with open(fpath, "r", encoding="utf-8") as f:
                    card = json.load(f)
                updated_str = card.get("updated_at")
                if updated_str and datetime.strptime(updated_str, "%Y-%m-%d %H:%M:%S") < cutoff:
                    os.remove(fpath)
            except Exception:
                continue

    def _generate_next_id(self) -> str:
        """Генерирует следующий сквозной 6-значный ID с учётом и pending-папки, и итогового реестра."""
        used_ids = [100000]
        for fname in os.listdir(self.pending_dir):
            if fname[:6].isdigit():
                used_ids.append(int(fname[:6]))
        if os.path.exists(REGISTRY_FILE):
            try:
                with open(REGISTRY_FILE, "r", encoding="utf-8") as f:
                    for row in json.load(f):
                        if str(row.get("id", "")).isdigit():
                            used_ids.append(int(row["id"]))
            except Exception:
                pass
        return f"{max(used_ids) + 1:06d}"

    def _find_file_by_id(self, card_id: str) -> str | None:
        for fname in os.listdir(self.pending_dir):
            if fname.startswith(f"{card_id}_") and fname.endswith(".json"):
                return os.path.join(self.pending_dir, fname)
        return None

    def get_card(self, card_id: str) -> dict | None:
        fpath = self._find_file_by_id(card_id)
        if not fpath:
            return None
        with open(fpath, "r", encoding="utf-8") as f:
            return json.load(f)

    def upsert_card(self, card_id: str | None, fields: dict, session_id: str = "console") -> dict:
        """Создаёт новую карточку или обновляет существующую по 6-значному card_id."""
        now = datetime.now()
        now_full = now.strftime("%Y-%m-%d %H:%M:%S")
        now_file_stamp = now.strftime("%Y-%m-%d_%H-%M")

        existing = self.get_card(card_id) if card_id else None
        if existing:
            card = existing
        else:
            new_id = self._generate_next_id()
            card = dict(EMPTY_CARD_TEMPLATE)
            card["id"] = new_id
            card["created_at"] = now_full

        card["updated_at"] = now_full
        card["session_id"] = session_id

        for k, v in fields.items():
            if k in card and k not in ("id", "created_at") and v is not None and v != "":
                card[k] = v

        fpath = self._find_file_by_id(card["id"])
        if not fpath:
            fpath = os.path.join(self.pending_dir, f"{card['id']}_{now_file_stamp}.json")

        with open(fpath, "w", encoding="utf-8") as f:
            json.dump(card, f, ensure_ascii=False, indent=2)
        return card

    def list_open_cards_summary(self) -> list[dict]:
        """Возвращает обезличенный список открытых карточек для системного контекста агента."""
        self._cleanup_expired()
        summaries = []
        for fname in sorted(os.listdir(self.pending_dir)):
            if not fname.endswith(".json"):
                continue
            try:
                with open(os.path.join(self.pending_dir, fname), "r", encoding="utf-8") as f:
                    c = json.load(f)
                summaries.append({
                    "card_id": c.get("id"),
                    "status": c.get("status"),
                    "updated_at": c.get("updated_at"),
                    "city": c.get("city"),
                    "door_model": c.get("door_model"),
                    "legal_form": c.get("legal_form"),
                    "company_name": c.get("company_name"),
                })
            except Exception:
                continue
        return summaries

    def delete_card(self, card_id: str) -> bool:
        """Удаляет временную карточку из pending после записи в delivery_registry.json."""
        fpath = self._find_file_by_id(card_id)
        if fpath and os.path.exists(fpath):
            os.remove(fpath)
            return True
        return False
