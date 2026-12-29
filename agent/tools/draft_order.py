import re
import json
from typing import Literal, Optional
from pydantic import BaseModel, Field
from openai import pydantic_function_tool

from agent.client_cards import ClientCardStore
from agent.pii_guard import PIIGuard

card_store = ClientCardStore()
pii_guard = PIIGuard()

class DraftDeliveryOrderArgs(BaseModel):
    card_id: Optional[str] = Field(default=None, description="6-значный ID существующей карточки клиента (если оформляем ранее посчитанный расчёт или дополняем черновик).")
    order_number: Optional[str] = Field(default=None, description="Номер заказа маркетплейса.")
    order_1c: Optional[str] = Field(default=None, description="Номер заказа 1С.")
    legal_form: Optional[Literal["ООО", "ИП", "АО", "физ. лицо"]] = Field(default=None, description="Правовая форма получателя.")
    company_name: Optional[str] = Field(default=None, description="Чистое название компании без кавычек и ООО/ИП/АО; для ИП — фамилия.")
    inn: Optional[str] = Field(default=None, description="Метка [INN_N] или ИНН получателя (обязателен ТОЛЬКО для ООО, ИП, АО; для физ. лица не требуется).")
    kpp: Optional[str] = Field(default=None, description="КПП организации (9 цифр, при наличии для ООО/АО).")
    last_name: Optional[str] = Field(default=None, description="Фамилия получателя.")
    first_name: Optional[str] = Field(default=None, description="Имя получателя.")
    middle_name: Optional[str] = Field(default=None, description="Отчество получателя.")
    phone: Optional[str] = Field(default=None, description="Метка [PHONE_N] или телефон получателя (обязателен для всех).")
    region: Optional[str] = Field(default=None, description="Субъект РФ.")
    city: Optional[str] = Field(default=None, description="Населённый пункт назначения.")
    street: Optional[str] = Field(default=None, description="Улица, проспект или СНТ.")
    house: Optional[str] = Field(default=None, description="Номер дома, корпуса, квартиры или участка.")
    delivery_to_door: bool = Field(default=True, description="True — доставка до двери, False — до терминала ТК.")
    door_model: Optional[str] = Field(default=None, description="Модель двери.")
    door_height_mm: Optional[int] = Field(default=None, description="Высота двери в мм.")
    door_width_mm: Optional[int] = Field(default=None, description="Ширина двери в мм.")
    opening: Optional[Literal["левая", "правая"]] = Field(default=None, description="Сторона открывания двери.")
    quantity: int = Field(default=1, description="Количество грузовых мест (штук).")
    length_cm: Optional[int] = Field(default=None, description="Длина упаковки в см.")
    width_cm: Optional[int] = Field(default=None, description="Ширина упаковки в см.")
    height_cm: Optional[int] = Field(default=None, description="Толщина упаковки в см.")
    weight_kg: Optional[int] = Field(default=None, description="Вес одного места в кг.")
    hard_crating: bool = Field(default=True, description="Жёсткая обрешётка (ЖУ) — по умолчанию True.")
    logist_notes: Optional[str] = Field(default=None, description="Комментарий для водителя ТК (ориентир проезда, условия ЗАТО).")

def prepare_order_draft(args: DraftDeliveryOrderArgs, context: dict) -> str:
    vault = context.get("vault", {})
    session_tag = context.get("session_tag", "000_1")

    raw_fields = args.model_dump(exclude={"card_id"})
    raw_fields["status"] = "draft"

    # Расшифровываем [PHONE_N] и [INN_N] ТОЛЬКО для сохранения чистого файла на диск
    if raw_fields.get("phone"):
        raw_fields["phone"] = pii_guard.unmask_text(raw_fields["phone"], vault)
    if raw_fields.get("inn"):
        raw_fields["inn"] = pii_guard.unmask_text(raw_fields["inn"], vault)

    saved_card = card_store.upsert_card(args.card_id, raw_fields, session_id=session_tag)

    # Проверяем полноту обязательных полей по сохранённой карточке
    missing = []
    if not saved_card.get("city"):
        missing.append("city (город назначения)")

    legal_form = saved_card.get("legal_form")
    is_business = legal_form in ("ООО", "ИП", "АО") or bool(saved_card.get("company_name"))
    real_inn = str(saved_card.get("inn") or "")
    real_phone = str(saved_card.get("phone") or "")

    # ИНН обязателен ТОЛЬКО для ООО, ИП и АО!
    if is_business:
        if len(re.sub(r"\D", "", real_inn)) not in (10, 12):
            missing.append("inn (10 или 12 цифр для ООО/ИП)")
    else:
        if not (saved_card.get("last_name") and saved_card.get("first_name")):
            missing.append("ФИО получателя (фамилия и имя)")

    if not re.match(r"^8\d{10}$", real_phone):
        missing.append("phone (11 цифр начиная с 8)")

    if saved_card.get("delivery_to_door") and not saved_card.get("street"):
        missing.append("street (улица/СНТ для доставки до двери)")

    # Возвращаем в LLM только обезличенную сводку (с метками вместо реальных цифр!)
    masked_summary, _ = pii_guard.mask_text(json.dumps(saved_card, ensure_ascii=False), vault)
    safe_card_for_llm = json.loads(masked_summary)

    if missing:
        return json.dumps({
            "card_id": saved_card["id"],
            "status": "blocked_missing_fields",
            "missing_fields": missing,
            "card": safe_card_for_llm,
            "message": "Черновик сохранён, но отправка заблокирована: не хватает обязательных полей.",
        }, ensure_ascii=False)

    return json.dumps({
        "card_id": saved_card["id"],
        "status": "pending_confirmation",
        "hitl_required": True,
        "card": safe_card_for_llm,
        "message": "Все обязательные поля заполнены. Выведи менеджеру сводку заявки и запроси подтверждение перед отправкой в Байкал Сервис.",
    }, ensure_ascii=False)

TOOL_DEF = pydantic_function_tool(
    DraftDeliveryOrderArgs,
    name="prepare_order_draft",
    description="Создание или дополнение карточки заявки на перевозку, проверка обязательных реквизитов (ИНН только для ООО/ИП) и запрос подтверждения человека (Human-in-the-Loop).",
)
