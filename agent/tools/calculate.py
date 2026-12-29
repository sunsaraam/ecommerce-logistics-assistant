import json
from typing import Literal, Optional
from pydantic import BaseModel, Field
from openai import pydantic_function_tool

from agent.client_cards import ClientCardStore
from agent.tools.helpers.loggers import log_baikal

card_store = ClientCardStore()

class CalculateDeliveryArgs(BaseModel):
    card_id: Optional[str] = Field(default=None, description="6-значный ID существующей карточки клиента (если уточняем ранее посчитанный вариант).")
    city: str = Field(description="Город назначения.")
    region: Optional[str] = Field(default=None, description="Субъект РФ.")
    street: Optional[str] = Field(default=None, description="Улица или СНТ (если указаны).")
    house: Optional[str] = Field(default=None, description="Номер дома или участка (если указаны).")
    delivery_to_door: bool = Field(default=False, description="True — доставка до адреса клиента, False — до терминала ТК.")
    hard_crating: bool = Field(default=True, description="Жёсткая обрешётка (ЖУ). По умолчанию всегда True; ставить False только если менеджер явно попросил без обрешётки.")
    door_model: str = Field(default="Стандартное место", description="Модель двери.")
    door_height_mm: Optional[int] = Field(default=None, description="Высота двери в мм.")
    door_width_mm: Optional[int] = Field(default=None, description="Ширина двери в мм.")
    opening: Optional[Literal["левая", "правая"]] = Field(default=None, description="Сторона открывания двери.")
    length_cm: int = Field(default=220, description="Длина упаковки в см.")
    width_cm: int = Field(default=120, description="Ширина упаковки в см.")
    height_cm: int = Field(default=20, description="Толщина упаковки в см.")
    weight_kg: int = Field(default=95, description="Вес одного места в кг.")
    quantity: int = Field(default=1, description="Количество мест (штук).")

def calculate_delivery(args: CalculateDeliveryArgs, context: dict) -> str:
    session_tag = context.get("session_tag", "000_1")
    volume_m3 = round((args.length_cm * args.width_cm * args.height_cm) / 1_000_000, 3)
    base_rate = 3200 if not args.delivery_to_door else 4400
    crating_cost = 1500 if args.hard_crating else 0
    weight_surcharge = max(0, (args.weight_kg - 80) * 18)
    total_cost = int((base_rate + crating_cost + weight_surcharge) * max(args.quantity, 1))

    api_request = {
        "from_city": "Саратов",
        "to_city": args.city,
        "delivery_to_door": args.delivery_to_door,
        "cargo": {
            "places": args.quantity,
            "weight_kg": args.weight_kg * args.quantity,
            "volume_m3": round(volume_m3 * args.quantity, 3),
            "dimensions_cm": [args.length_cm, args.width_cm, args.height_cm],
            "hard_crating": args.hard_crating,
        },
    }
    api_response = {
        "carrier": "Байкал Сервис",
        "estimated_cost_rub": total_cost,
        "hard_crating_included": args.hard_crating,
        "crating_cost_rub": crating_cost * max(args.quantity, 1),
        "transit_days": "3–5 рабочих дней",
    }
    log_baikal("calculate", "/v2/calculator", api_request, api_response, session_tag=session_tag)

    card_fields = args.model_dump(exclude={"card_id"})
    card_fields["status"] = "calculated"
    card_fields["actual_delivery_rub"] = float(total_cost)
    saved_card = card_store.upsert_card(args.card_id, card_fields, session_id=session_tag)

    return json.dumps({
        "card_id": saved_card["id"],
        **api_response,
    }, ensure_ascii=False)

TOOL_DEF = pydantic_function_tool(
    CalculateDeliveryArgs,
    name="calculate_delivery",
    description="Предварительный расчёт стоимости доставки (с жёсткой обрешёткой по умолчанию) и сохранение карточки расчёта.",
)
