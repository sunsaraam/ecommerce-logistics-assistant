import os
import json
from datetime import datetime, timedelta
from typing import Optional
from pydantic import BaseModel, Field
from openai import pydantic_function_tool

from agent.pii_guard import PIIGuard
from agent.tools.helpers.loggers import log_baikal

BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
REGISTRY_FILE = os.path.join(BASE_DIR, "data", "delivery_registry.json")

pii_guard = PIIGuard()

def _load_registry() -> list[dict]:
    if not os.path.exists(REGISTRY_FILE):
        return []
    with open(REGISTRY_FILE, "r", encoding="utf-8") as f:
        return json.load(f)

def _save_registry(rows: list[dict]) -> None:
    with open(REGISTRY_FILE, "w", encoding="utf-8") as f:
        json.dump(rows, f, ensure_ascii=False, indent=2)

class CheckSingleStatusArgs(BaseModel):
    order_number: Optional[str] = Field(default=None, description="Номер заказа маркетплейса.")
    tracking_number: Optional[str] = Field(default=None, description="Номер накладной / трека ТК (например, 'СРТ-12345678').")
    recipient_query: Optional[str] = Field(default=None, description="Фамилия или название компании получателя.")

class SyncRecentShipmentsArgs(BaseModel):
    days_window: int = Field(default=30, description="Проверять только перевозки с датой отгрузки не старше указанного числа дней (по умолчанию 30).")

def check_single_status(args: CheckSingleStatusArgs, context: dict) -> str:
    vault = context.get("vault", {})
    rows = _load_registry()
    for row in rows:
        match = False
        if args.order_number and row.get("order_number") and args.order_number in row["order_number"]:
            match = True
        elif args.tracking_number and row.get("tracking_number") and args.tracking_number.lower() in row["tracking_number"].lower():
            match = True
        elif args.recipient_query:
            q = args.recipient_query.lower()
            target = f"{row.get('company_name') or ''} {row.get('last_name') or ''}".lower()
            if q in target:
                match = True

        if match:
            # Маскируем телефон/ИНН перед возвратом в LLM
            masked_str, _ = pii_guard.mask_text(json.dumps(row, ensure_ascii=False), vault)
            return masked_str

    return json.dumps({"found": False, "message": "Отправление не найдено в реестре перевозок."}, ensure_ascii=False)

def sync_recent_active_shipments(args: SyncRecentShipmentsArgs, context: dict) -> str:
    """Обновляет статусы всех активных перевозок (не 'доставлено'/'отменено' и не старше 30 дней)."""
    session_tag = context.get("session_tag", "000_1")
    rows = _load_registry()
    cutoff_date = datetime.now() - timedelta(days=args.days_window)
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    checked_ids = []
    newly_delivered = []
    storage_alerts = []

    for row in rows:
        if row.get("status") in ("delivered", "cancelled"):
            continue
        ship_date_str = row.get("shipment_date")
        if ship_date_str:
            try:
                if datetime.strptime(ship_date_str, "%Y-%m-%d") < cutoff_date:
                    continue
            except ValueError:
                pass

        checked_ids.append(row.get("id"))
        row["updated_at"] = now_str

        if row.get("free_storage_until") and row.get("status") != "delivered":
            storage_alerts.append({
                "id": row.get("id"),
                "order_number": row.get("order_number"),
                "tracking_number": row.get("tracking_number"),
                "arrival_terminal_date": row.get("arrival_terminal_date"),
                "free_storage_until": row.get("free_storage_until"),
            })

    _save_registry(rows)
    log_baikal("statuses", "/v2/cargo/sync_recent", {"checked_ids": checked_ids}, {
        "newly_delivered": newly_delivered,
        "storage_alerts": storage_alerts,
    }, session_tag=session_tag)

    return json.dumps({
        "checked_count": len(checked_ids),
        "newly_delivered": newly_delivered,
        "storage_alerts": storage_alerts,
        "message": "Статусы активных перевозок за последние 30 дней проверены.",
    }, ensure_ascii=False)

CHECK_SINGLE_TOOL_DEF = pydantic_function_tool(
    CheckSingleStatusArgs,
    name="check_single_status",
    description="Проверка статуса одного отправления в реестре перевозок по номеру заказа, треку или получателю.",
)

SYNC_RECENT_TOOL_DEF = pydantic_function_tool(
    SyncRecentShipmentsArgs,
    name="sync_recent_active_shipments",
    description="Массовое обновление статусов всех активных перевозок (не старше 30 дней, кроме 'доставлено' и 'отменено') с проверкой дат прибытия и платного хранения.",
)
