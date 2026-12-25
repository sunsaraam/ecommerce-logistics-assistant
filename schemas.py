from typing import Literal, Optional, Annotated, Union
from annotated_types import Ge
from pydantic import BaseModel, Field

# Ветка 1: Пауза в диалоге (не требует ни товаров, ни адреса, ни реквизитов)
class Pause(BaseModel):
    step1_intent_thought: str = Field(
        description="Шаг 1: краткое рассуждение, почему сообщение является ТОЛЬКО просьбой подождать и не содержит ни города, ни адреса, ни товара, ни номера заказа (1 предложение)"
    )
    intent: Literal["pause"] = Field(
        description="Намерение пользователя: просьба подождать или отложить расчёт"
    )
    reply_hint: str = Field(
        description="Короткое подтверждение готовности подождать (1 предложение)"
    )

# Ветка 2: Проверка статуса отправленного груза (нужен только номер заказа/накладной или получатель)
class Status(BaseModel):
    step1_intent_thought: str = Field(
        description="Шаг 1: краткое рассуждение, что клиент запрашивает статус груза (1 предложение)"
    )
    intent: Literal["status"] = Field(
        description="Намерение пользователя: узнать статус или местонахождение груза"
    )
    order_number: Optional[str] = Field(
        default=None,
        description="Номер заказа маркетплейса (например, '0140445567-2032-1', 'MP12345057-001', '65 555 555 912')"
    )
    tracking_number: Optional[str] = Field(
        default=None,
        description="Номер трека / накладной транспортной компании (например, 'СРТ-12345678', 'CI132225533RU', 'Ул-е123455', '61112223', '6499 7171 7575')"
    )
    recipient_query: Optional[str] = Field(
        default=None,
        description="Фамилия получателя или название компании, если номер накладной не указан"
    )
    missing_fields: list[str] = Field(
        default_factory=list,
        description="Список недостающих идентификаторов для поиска груза (например, ['order_number'] если не указаны ни номер, ни получатель)"
    )
    is_ready_for_action: bool = Field(
        description="True — указан номер заказа/трек номер транспортной компании или данные получателя для поиска; False — данных для поиска нет"
    )

# Ветка 3: Предварительный расчёт стоимости доставки (лёгкая схема — без ИНН, ФИО и телефона)
class Calculate(BaseModel):
    step1_intent_thought: str = Field(
        description="Шаг 1: краткое рассуждение, что требуется предварительный расчёт стоимости доставки (1 предложение)"
    )
    intent: Literal["calculate"] = Field(
        description="Намерение пользователя: предварительный расчёт стоимости перевозки"
    )
    step2_entities_thought: str = Field(
        description="Шаг 2: разбор модели двери из каталога и её габаритов/веса (1 предложение)"
    )
    cargo_type: Optional[str] = Field(default=None, description="Обобщённый тип груза (например, 'дверь', 'нестандартная дверь 2400x1000', 'погонаж')")
    cargo_model: Optional[str] = Field(default=None, description="Серия или модель изделия без слова 'дверь'")
    quantity: Annotated[int, Ge(1)] = Field(default=1, description="Количество грузовых мест (по умолчанию 1, если число штук явно не указано)")
    length_cm: Annotated[int, Ge(0)] = Field(default=0, description="Длина упаковки одного места в см из <retrieved_context> или после пересчета")
    width_cm: Annotated[int, Ge(0)] = Field(default=0, description="Ширина упаковки одного места в см из <retrieved_context> или после пересчета")
    height_cm: Annotated[int, Ge(0)] = Field(default=0, description="Толщина упаковки одного места в см из <retrieved_context> или после пересчета")
    weight_kg: Annotated[int, Ge(0)] = Field(default=0, description="Вес одного грузового места в кг из <retrieved_context> или после пересчета")

    step3_address_thought: str = Field(
        description="Шаг 3: анализ нормализованного направления и способа доставки — до адреса или до терминала (1 предложение)"
    )
    region: Optional[str] = Field(default=None, description="Субъект РФ в формате ФИАС / Байкал Сервис")
    city: Optional[str] = Field(default=None, description="Населённый пункт без приставки г./п./с.")
    street: Optional[str] = Field(default=None, description="Улица, проспект, шоссе или СНТ без номера дома")
    house: Optional[str] = Field(default=None, description="Номер дома, корпуса, квартиры или участка")
    delivery_to_door: bool = Field(default=False, description="True — доставка до адреса; False — доставка до терминала ТК")

    step4_risk_thought: str = Field(
        description="Шаг 4: проверка наличия города/габаритов и логистических ограничений (ЗАТО, отдалённый район)"
    )
    missing_fields: list[str] = Field(default_factory=list, description="Список пропущенных полей для расчёта (например, ['city'])")
    is_ready_for_action: bool = Field(default=False, description="True — города и габаритов достаточно для расчёта; False — нужны уточнения")
    logist_notes: Optional[str] = Field(default=None, description="Комментарий или предупреждение о рисках для логиста")


# Ветка 4: Оформление заявки на отправку (полная схема с реквизитами получателя)
class CreateOrder(Calculate):
    step1_intent_thought: str = Field(
        description="Шаг 1: краткое рассуждение, что требуется оформление заявки на отправку груза (1 предложение)"
    )
    intent: Literal["create_order"] = Field(
        description="Намерение пользователя: оформление заявки/накладной на отправку"
    )
    order_number: Optional[str] = Field(default=None, description="Номер заказа маркетплейса или накладной")
    legal_form: Optional[Literal["ООО", "ИП", "АО", "физ. лицо"]] = Field(default=None, description="Правовая форма получателя")
    company_name: Optional[str] = Field(default=None, description="Чистое название компании без кавычек и ООО/ИП/АО")
    inn: Optional[str] = Field(default=None, pattern=r"^\d{10,12}$", description="ИНН получателя (10 или 12 цифр)")
    last_name: Optional[str] = Field(default=None, description="Фамилия получателя")
    first_name: Optional[str] = Field(default=None, description="Имя получателя")
    middle_name: Optional[str] = Field(default=None, description="Отчество получателя")
    phone: Optional[str] = Field(default=None, pattern=r"^8\d{10}$", description="Телефон получателя в формате 89XXXXXXXXX")
    delivery_to_door: bool = Field(default=True, description="True — доставка до адреса; False — доставка до терминала ТК")
    delivery_expense: Annotated[float, Ge(0.0)] = Field(default=0.0, description="Стоимость перевозки в рублях (0.0 если не названа)")


    # === ШАГ 4: Аудит рисков, проверка полноты данных и комментарий для ТК ===
    step4_risk_thought: str = Field(
        description="Шаг 4: аудит заявки для логиста — проверка пропущенных обязательных реквизитов, совпадения адреса с нашей компанией, ЗАТО и отдаленных районов"
    )
    missing_fields: list[str] = Field(
        default_factory=list,
        description="Список пропущенных обязательных полей для текущей задачи (например, ['inn', 'phone'] для заявки от ООО или ['city'] если не указан город)"
    )
    is_ready_for_action: bool = Field(
        default=False,
        description="True — все обязательные поля для выбранного intent заполнены и критических блокеров нет; False — требуются уточнения у менеджера"
    )
    logist_notes: Optional[str] = Field(
        default=None,
        description="Рабочий комментарий в накладную для ТК и водителя (ориентиры проезда без номера дома, просьба позвонить на месте, условия въезда в ЗАТО); null — если особых условий нет"
    )

class IntentRouter(BaseModel):
    step1_intent_thought: str
    intent: Literal["create_order", "calculate", "status", "pause"]
    model: Optional[str] = None
    height_mm: Optional[int] = None
    width_mm: Optional[int] = None

ROUTES_MAP = {
    "create_order": CreateOrder,
    "calculate": Calculate,
    "status": Status,
    "pause": Pause,
}

# Корневая обёртка SGR с маршрутизацией (Routing) по намерению на Шаге 1
class SGRResponse(BaseModel):
    route: Union[CreateOrder, Calculate, Status, Pause] = Field(
        discriminator="intent",
    )

