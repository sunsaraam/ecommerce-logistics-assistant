import os
import re
import json
from typing import Optional
from pydantic import BaseModel, Field, field_validator
from openai import pydantic_function_tool

from rag.retriever import DoorRetriever

# Инициализируем твой готовый гибридный ретривер один раз
door_retriever = DoorRetriever()

# Мини-таблица текущих перевозок (локальная заглушка вместо CRM/SQL)
SHIPMENTS_TABLE = [
    {"order_number": "0140445567-2032-1", "tracking_number": "СРТ-12345678", "recipient": "ООО ВЕКТОР", "city": "Воркута", "status": "В пути (транзитный терминал Сыктывкар)", "eta": "28.12.2026"},
    {"order_number": "LM-445566", "tracking_number": "СРТ-87654321", "recipient": "ИП Волков", "city": "Самара", "status": "Готов к выдаче на терминале ТК", "eta": "26.12.2026"},
]

# Локальный справочник ограничений маршрута (точка роста: внешний гео-поиск / реестр ЗАТО)
RESTRICTED_CITIES = {
    "саров": {"risk": "zato", "note": "Закрытый город (ЗАТО): требуется пропуск, погрузочно-разгрузочные работы (ПРР) недоступны."},
    "заречный": {"risk": "zato", "note": "Закрытый город (ЗАТО): требуется пропуск на въезд транспорта, ПРР ограничены."},
    "усть-нера": {"risk": "remote_area", "note": "Отдалённый населённый пункт без терминала ТК: редкий развоз, повышенный тариф."},
    "воркута": {"risk": "remote_area", "note": "Отдалённый район Крайнего Севера: увеличенный срок доставки."},
    "саратов": {"risk": "same_city", "note": "Город получателя совпадает с городом отправителя (г. Саратов) — возможна доставка собственным транспортом."},
}

# === 1. Pydantic-модели входных параметров инструментов ===

class SearchDoorCatalogArgs(BaseModel):
    model: Optional[str] = Field(default=None, description="Серия или модель двери без слова 'дверь' (например, 'TERMO Premium 1', '90 PP', 'NEXT'). Null, если не указана.")
    height_mm: Optional[int] = Field(default=None, description="Высота дверного блока в миллиметрах (например, 2050 или 2400).")
    width_mm: Optional[int] = Field(default=None, description="Ширина дверного блока в миллиметрах (например, 860 или 960).")

class CheckRouteRestrictionsArgs(BaseModel):
    city: str = Field(description="Название населённого пункта назначения без приставки г./п./с. (например, 'Саров', 'Воркута', 'Казань').")
    region: Optional[str] = Field(default=None, description="Субъект РФ (например, 'Нижегородская обл.').")
    delivery_to_door: bool = Field(default=True, description="True — доставка до двери/адреса, False — до терминала ТК.")

class CalculateDeliveryArgs(BaseModel):
    city: str = Field(description="Город назначения.")
    delivery_to_door: bool = Field(default=False, description="True — до адреса клиента, False — до терминала ТК.")
    length_cm: int = Field(default=220, description="Длина упаковки одного места в см.")
    width_cm: int = Field(default=120, description="Ширина упаковки одного места в см.")
    height_cm: int = Field(default=20, description="Толщина упаковки одного места в см.")
    weight_kg: int = Field(default=95, description="Вес одного грузового места в кг.")
    quantity: int = Field(default=1, description="Количество грузовых мест (штук).")

class CheckDeliveryStatusArgs(BaseModel):
    order_number: Optional[str] = Field(default=None, description="Номер заказа маркетплейса (например, '0140445567-2032-1').")
    tracking_number: Optional[str] = Field(default=None, description="Номер накладной / трек-номер ТК (например, 'СРТ-12345678').")
    recipient_query: Optional[str] = Field(default=None, description="Название компании или фамилия получателя.")

class CreateDeliveryOrderArgs(BaseModel):
    city: str = Field(description="Город назначения.")
    street: Optional[str] = Field(default=None, description="Улица, проспект или СНТ.")
    house: Optional[str] = Field(default=None, description="Номер дома, корпуса, квартиры или участка.")
    delivery_to_door: bool = Field(default=True, description="True — доставка до двери, False — до терминала ТК.")
    recipient_name: str = Field(description="Наименование организации (ООО/ИП) или ФИО физлица-получателя.")
    inn: Optional[str] = Field(default=None, description="ИНН получателя (10 или 12 цифр — обязательно для ООО/ИП/АО).")
    phone: str = Field(description="Телефон получателя в формате 89XXXXXXXXX (11 цифр).")
    cargo_model: str = Field(default="Стандартное место", description="Модель двери или описание груза.")
    quantity: int = Field(default=1, description="Количество мест (штук).")
    length_cm: int = Field(default=220, description="Длина упаковки в см.")
    width_cm: int = Field(default=120, description="Ширина упаковки в см.")
    height_cm: int = Field(default=20, description="Толщина упаковки в см.")
    weight_kg: int = Field(default=95, description="Вес одного места в кг.")
    logist_notes: Optional[str] = Field(default=None, description="Комментарий или ориентир для водителя ТК.")
    confirmed_by_human: bool = Field(
        default=False,
        description="Флаг явного подтверждения от человека (Human-in-the-Loop). При первом формировании заявки всегда передавать False."
    )

    @field_validator("phone", mode="before")
    @classmethod
    def normalize_phone(cls, v: str) -> str:
        digits = re.sub(r"\D", "", str(v or ""))
        if len(digits) == 11 and digits.startswith("7"):
            digits = "8" + digits[1:]
        return digits

# === 2. Реализация функций инструментов ===

def search_door_catalog(args: SearchDoorCatalogArgs) -> str:
    call_params = [v for v in (args.model, args.height_mm, args.width_mm) if v is not None]
    results = door_retriever.retrieve(*call_params)
    return json.dumps({"matches": results}, ensure_ascii=False)

def check_route_restrictions(args: CheckRouteRestrictionsArgs) -> str:
    city_key = args.city.strip().lower()
    restriction = RESTRICTED_CITIES.get(city_key)
    if restriction:
        return json.dumps(
            {"city": args.city, "is_restricted": True, **restriction},
            ensure_ascii=False,
        )
    return json.dumps(
        {"city": args.city, "is_restricted": False, "risk": "normal", "note": "Стандартная зона обслуживания ТК."},
        ensure_ascii=False,
    )

def calculate_delivery(args: CalculateDeliveryArgs) -> str:
    # Упрощённая формула тарифа для эмуляции API ТК (точка роста: боевой API Байкал Сервис)
    volume_m3 = round((args.length_cm * args.width_cm * args.height_cm) / 1_000_000, 3)
    base_rate = 3200 if not args.delivery_to_door else 4400
    weight_surcharge = max(0, (args.weight_kg - 80) * 18)
    total_cost = int((base_rate + weight_surcharge) * max(args.quantity, 1))
    return json.dumps(
        {
            "carrier": "Байкал Сервис (расчётная оценка)",
            "city": args.city,
            "delivery_to_door": args.delivery_to_door,
            "volume_m3_per_unit": volume_m3,
            "estimated_cost_rub": total_cost,
            "transit_days": "3–5 рабочих дней",
        },
        ensure_ascii=False,
    )

def check_delivery_status(args: CheckDeliveryStatusArgs) -> str:
    for row in SHIPMENTS_TABLE:
        if args.order_number and args.order_number in row["order_number"]:
            return json.dumps({"found": True, **row}, ensure_ascii=False)
        if args.tracking_number and args.tracking_number.lower() in row["tracking_number"].lower():
            return json.dumps({"found": True, **row}, ensure_ascii=False)
        if args.recipient_query and args.recipient_query.lower() in row["recipient"].lower():
            return json.dumps({"found": True, **row}, ensure_ascii=False)
    return json.dumps({"found": False, "message": "Отправление не найдено в реестре перевозок."}, ensure_ascii=False)

def create_delivery_order(args: CreateDeliveryOrderArgs) -> str:
    # Проверка обязательных реквизитов (Политика безопасности)
    missing = []
    is_company = any(tag in args.recipient_name.upper() for tag in ("ООО", "ИП", "АО"))
    if is_company and not (args.inn and len(re.sub(r"\D", "", args.inn)) in (10, 12)):
        missing.append("inn (10 или 12 цифр)")
    if not re.match(r"^8\d{10}$", args.phone):
        missing.append("phone (11 цифр начиная с 8)")
    if args.delivery_to_door and not args.street:
        missing.append("street")

    if missing:
        return json.dumps(
            {
                "status": "blocked_missing_fields",
                "missing_fields": missing,
                "message": "Создание заявки заблокировано политикой: не заполнены обязательные поля.",
            },
            ensure_ascii=False,
        )

    # Механизм Human-in-the-Loop (HITL): без подтверждения человека создаём только черновик
    if not args.confirmed_by_human:
        return json.dumps(
            {
                "status": "pending_confirmation",
                "hitl_required": True,
                "message": "Требуется подтверждение менеджера перед отправкой заявки в ТК.",
                "draft": args.model_dump(exclude={"confirmed_by_human"}),
            },
            ensure_ascii=False,
        )

    # Если человек подтвердил — регистрируем заявку
    return json.dumps(
        {
            "status": "created",
            "waybill_id": "DRAFT-TK-2026-0091",
            "message": "Заявка подтверждена менеджером и поставлена в очередь на передачу в ТК.",
        },
        ensure_ascii=False,
    )

# === 3. Реестр инструментов для OpenAI-совместимого API ===

TOOLS_SCHEMA = [
    pydantic_function_tool(SearchDoorCatalogArgs, name="search_door_catalog", description="Поиск двери в каталоге для получения габаритов упаковки и веса."),
    pydantic_function_tool(CheckRouteRestrictionsArgs, name="check_route_restrictions", description="Проверка города назначения на логистические ограничения (ЗАТО, отдалённый район, совпадение с Саратовом)."),
    pydantic_function_tool(CalculateDeliveryArgs, name="calculate_delivery", description="Предварительный расчёт стоимости и сроков доставки груза."),
    pydantic_function_tool(CheckDeliveryStatusArgs, name="check_delivery_status", description="Проверка статуса отправленного груза по номеру заказа, треку или получателю."),
    pydantic_function_tool(CreateDeliveryOrderArgs, name="create_delivery_order", description="Подготовка и оформление заявки на перевозку (требует подтверждения человека)."),
]

TOOL_EXECUTORS = {
    "search_door_catalog": (SearchDoorCatalogArgs, search_door_catalog),
    "check_route_restrictions": (CheckRouteRestrictionsArgs, check_route_restrictions),
    "calculate_delivery": (CalculateDeliveryArgs, calculate_delivery),
    "check_delivery_status": (CheckDeliveryStatusArgs, check_delivery_status),
    "create_delivery_order": (CreateDeliveryOrderArgs, create_delivery_order),
}
