from typing import Literal, Optional
from pydantic import BaseModel, Field

# Эталонная JSON-схема
class OrderData(BaseModel):
    intent: Literal["create_order", "calculate", "status", "pause"] = Field(
        description="Тип задачи: 'create_order' (оформить заявку), 'calculate' (рассчитать доставку), 'status' (узнать статус груза), 'pause' (просьба подождать/пауза)"
    )
    order_number: Optional[str] = Field(
        default=None,
        description="Номер заказа маркетплейса или накладной без названия площадки (например, '0140445567-2032-1' или 'LM-445566')"
    )
    legal_form: Optional[str] = Field(
        default=None,
        description="Организационно-правовая форма получателя: 'ООО', 'ИП', 'АО' или 'физ. лицо'"
    )
    company_name: Optional[str] = Field(
        default=None,
        description="Чистое название компании без кавычек и без приставки ООО/ИП; для ИП — только фамилия (например, 'ВЕКТОР', 'Сидоров')"
    )
    inn: Optional[str] = Field(
        default=None,
        description="ИНН получателя (строго 10 или 12 цифр)"
    )
    last_name: Optional[str] = Field(default=None, description="Фамилия контактного лица получателя")
    first_name: Optional[str] = Field(default=None, description="Имя контактного лица получателя")
    middle_name: Optional[str] = Field(default=None, description="Отчество контактного лица получателя")
    phone: Optional[str] = Field(
        default=None,
        description="Телефон получателя строго в формате 11 цифр начиная с 8 без пробелов, скобок и дефисов (например, '89271112233')"
    )
    cargo_type: Optional[str] = Field(
        default=None,
        description="Только тип изделия без названия модели (например, 'дверь', 'нестандартная дверь 2400x1000', 'погонаж')"
    )
    cargo_model: Optional[str] = Field(
        default=None,
        description="Только модель изделия с серией/размером без слова 'дверь' (например, 'Снегирь 45', 'Профессор', 'Супер Омега', 'квартирка')"
    )
    quantity: int = Field(
        default=1,
        description="Количество товара (штук) в заказе (целое число; 0 — если товар не указан)"
    )
    region: Optional[str] = Field(
        default=None,
        description="Полное название субъекта РФ (например, 'Республика Коми', 'Саратовская область', 'Нижегородская область')"
    )
    city: Optional[str] = Field(
        default=None,
        description="Населенный пункт без приставки г./п./с. (например, 'Воркута', 'Саратов', 'Саров', 'Усть-Нера')"
    )
    street: Optional[str] = Field(
        default=None,
        description="Улица, проспект, шоссе или СНТ без номера дома/участка (например, 'ул. Московская', 'снт Вишенка')"
    )
    house: Optional[str] = Field(
        default=None,
        description="Номер дома, корпуса, квартиры, участка или ориентир (например, 'д. 10, корп. 2', 'уч. 57', '8-64')"
    )
    delivery_to_door: bool = Field(
        default=True,
        description="True — доставка до адреса клиента или склада партнеров по конкретному адресу; False — доставка до терминала ТК"
    )
    delivery_expense: float = Field(
        default=0.0,
        description="Стоимость перевозки в рублях (всегда ставить 0.0, если цена явно не названа в тексте)"
    )
    logist_notes: Optional[str] = Field(
        default=None,
        description="Заметки и предупреждения для логиста: нехватка реквизитов для create_order (ИНН, ФИО, телефон), отсутствие региона или точного номера дома, закрытый город ЗАТО (нужен пропуск, ПРР недоступны), отдаленный населенный пункт без терминала ТК (редкий развоз, высокая цена)"
    )
    tokens_used: int = Field(default=0, description="Количество потраченных токенов (заполняется программно)")
