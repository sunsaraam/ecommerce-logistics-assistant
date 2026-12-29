import os
import json
from datetime import datetime
from pydantic import BaseModel, Field
from openai import pydantic_function_tool

from agent.client_cards import ClientCardStore
from agent.tools.helpers.loggers import log_baikal

BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
REGISTRY_FILE = os.path.join(BASE_DIR, "data", "delivery_registry.json")

card_store = ClientCardStore()

class SendToBaikalArgs(BaseModel):
    card_id: str = Field(description="6-значный ID подтверждённой карточки клиента из data/clients_pending/.")
    confirmed_by_human: bool = Field(description="Должно быть True — вызывается ТОЛЬКО после явного подтверждения менеджера.")

def _move_card_to_registry(card: dict) -> None:
    rows = []
    if os.path.exists(REGISTRY_FILE):
        with open(REGISTRY_FILE, "r", encoding="utf-8") as f:
            rows = json.load(f)
    rows.append(card)
    with open(REGISTRY_FILE, "w", encoding="utf-8") as f:
        json.dump(rows, f, ensure_ascii=False, indent=2)

def send_confirmed_order_to_baikal(args: SendToBaikalArgs, context: dict) -> str:
    session_tag = context.get("session_tag", "000_1")
    if not args.confirmed_by_human:
        return json.dumps({
            "status": "rejected_no_confirmation",
            "message": "Отправка в API Байкал Сервис запрещена без явного подтверждения менеджера.",
        }, ensure_ascii=False)

    card = card_store.get_card(args.card_id)
    if not card:
        return json.dumps({
            "status": "not_found",
            "message": f"Карточка {args.card_id} не найдена в открытых черновиках.",
        }, ensure_ascii=False)

    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    waybill_num = f"СРТ-{datetime.now().strftime('%H%M%S')}"

    baikal_request = {
        "origin": {"city": "Саратов", "terminal": "Ленинский", "pickup_from_address": False},
        "destination": {
            "region": card.get("region"),
            "city": card.get("city"),
            "street": card.get("street"),
            "house": card.get("house"),
            "delivery_to_door": card.get("delivery_to_door", True),
        },
        "recipient": {
            "legal_form": card.get("legal_form") or "физ. лицо",
            "company_name": card.get("company_name"),
            "inn": card.get("inn"),
            "kpp": card.get("kpp"),
            "full_name": " ".join(filter(None, [card.get("last_name"), card.get("first_name"), card.get("middle_name")])),
            "phone": card.get("phone"),
        },
        "cargo": {
            "description": f"Дверь входная {card.get('door_model')} ({card.get('door_height_mm')}x{card.get('door_width_mm')}, {card.get('opening') or 'стандарт'})",
            "places": card.get("quantity", 1),
            "weight_kg": card.get("weight_kg", 95) * card.get("quantity", 1),
            "dimensions_cm": [card.get("length_cm", 220), card.get("width_cm", 120), card.get("height_cm", 20)],
            "hard_crating": card.get("hard_crating", True),
        },
        "comment": card.get("logist_notes"),
    }
    baikal_response = {
        "status": "accepted",
        "waybill_number": waybill_num,
        "carrier": "Байкал Сервис",
    }
    log_baikal("orders", "/v2/order/create", baikal_request, baikal_response, session_tag=session_tag)

    # Переносим карточку с тем же 6-значным ID в итоговый реестр перевозок и удаляем из pending
    card["status"] = "ready_to_ship"
    card["tracking_number"] = waybill_num
    card["shipment_date"] = datetime.now().strftime("%Y-%m-%d")
    card["updated_at"] = now_str
    _move_card_to_registry(card)
    card_store.delete_card(args.card_id)

    return json.dumps({
        "status": "created",
        "card_id": args.card_id,
        "waybill_number": waybill_num,
        "message": "Заявка передана в Байкал Сервис, записана в реестр перевозок, временная карточка удалена.",
    }, ensure_ascii=False)

TOOL_DEF = pydantic_function_tool(
    SendToBaikalArgs,
    name="send_confirmed_order_to_baikal",
    description="Отправка подтверждённой менеджером карточки заявки в API Байкал Сервис, запись в реестр перевозок и удаление временной карточки.",
)
