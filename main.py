import os
import re
from typing import Literal
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field
from openai import OpenAI

# 1. Загружаем ключи из .env
load_dotenv()
YANDEX_API_KEY = os.getenv("YANDEX_API_KEY")
YANDEX_FOLDER_ID = os.getenv("YANDEX_FOLDER_ID")

# 2. Создаем приложение FastAPI
app = FastAPI(title="AI-ассистент логиста")

# 3. Подключаемся к YandexGPT через OpenAI-совместимый API
client = OpenAI(
    base_url="https://ai.api.cloud.yandex.net/v1",
    api_key=YANDEX_API_KEY,
    default_headers={"OpenAI-Project": YANDEX_FOLDER_ID}
)

# 4. Эталонная JSON-схема (Итерация 2: жесткий Literal для intent и строгие правила)
class OrderData(BaseModel):
    intent: Literal["calculate", "create_order", "status", "pause"] = Field(
        description="Строго одно из 4 значений: 'calculate' (посчитать/цена), 'create_order' (оформить/занести/сделать доставку), 'status' (где груз/статус) или 'pause' (подожди/уточню)"
    )
    order_number: str = Field(
        description="Номер заказа маркетплейса или пустая строка '', если заказ прямой без номера"
    )
    legal_form: Literal["Физ.лицо", "ИП", "ООО", ""] = Field(
        description="Правовая форма получателя: строго 'Физ.лицо', 'ИП', 'ООО' или ''"
    )
    company_name: str = Field(
        description="ТОЛЬКО название юрлица без слов ООО/ИП (например, 'ВЕКТОР' для ООО ВЕКТОР, 'Волков' для ИП Волков). НИКОГДА не записывай сюда модель двери!"
    )
    inn: str = Field(
        description="ИНН организации или ИП (10 или 12 цифр) или пустая строка '', если не указан"
    )
    last_name: str = Field(
        description="Фамилия контактного лица на приемке (с заглавной буквы). Если ИП и контакт не назван — возьми фамилию из ИП (например, 'Волков' для ИП Волков)"
    )
    first_name: str = Field(
        description="Имя контактного лица на приемке (с заглавной буквы) или пустая строка '', если не указано"
    )
    middle_name: str = Field(
        description="Отчество контактного лица (с заглавной буквы) или пустая строка '', если не указано"
    )
    phone: str = Field(
        description="Телефон контактного лица строго 11 цифр начиная с 8 без плюса и скобок (например, 89271234567) или ''"
    )
    door_model: str = Field(
        description="Чистое название модели двери без размеров, открывания и слова 'дверь' (например, 'Снегирь 45', 'Профессор', 'Супер Омега', 'квартирка') или ''"
    )
    quantity: int = Field(
        description="Количество дверей в заказе (целое число, по умолчанию 1, или 0 если это статус/пауза). НЕ путать с ценой!"
    )
    region: str = Field(
        description="Субъект РФ (область, республика, край — например, 'Республика Коми' для Воркуты, 'Самарская область' для Самары). НЕ пиши сюда название города! Если регион спорный — оставь ''"
    )
    city: str = Field(
        description="Нормализованный населенный пункт с типом (например, 'г. Воркута', 'г. Саратов', 'п. Пробуждение')"
    )
    street: str = Field(
        description="ТОЛЬКО улица, проспект, шоссе или СНТ (например, 'СНТ Вишенка', 'ул. Попова', 'Дзержинское шоссе'). НИКОГДА не пиши сюда модель двери!"
    )
    house: str = Field(
        description="Номер дома, корпуса, квартиры или участка (например, 'д. 15', 'уч. 57', 'д. 8, кв. 64') или ''"
    )
    delivery_to_door: bool = Field(
        description="По умолчанию True (доставка до адреса клиента или склада партнеров). Ставить False только если явно просят посчитать/везти 'до терминала ТК'"
    )
    delivery_expense: float = Field(
        description="Всегда 0.0! Никогда не подставляй сюда номер дома, участка или количество дверей"
    )
    logist_notes: str = Field(
        description="Замечания логисту: предупреди, если город/поселок спорный (Ложка, Коминтерн), не указан город, или для ООО/ИП не хватает ИНН/телефона/контакта. Если всё ок — ''"
    )
    tokens_used: int = 0

class ParseRequest(BaseModel):
    raw_text: str
    temperature: float = 0.1

# Детерминированная постобработка (чистим формат кодом Python)
def postprocess_order(data: OrderData) -> OrderData:
    # 1. Жестко обнуляем расход на ТК до запроса в API ТК
    data.delivery_expense = 0.0

    # 2. Чистим телефон до формата 89XXXXXXXXX
    digits = re.sub(r"\D", "", data.phone)
    if len(digits) == 11 and digits.startswith("7"):
        data.phone = "8" + digits[1:]
    elif len(digits) == 10 and digits.startswith("9"):
        data.phone = "8" + digits
    elif len(digits) == 11 and digits.startswith("8"):
        data.phone = digits

    # 3. Убираем дубль правовой формы из company_name
    data.company_name = re.sub(r"^(ООО|ИП|ОАО|ЗАО)\s+", "", data.company_name.strip(), flags=re.IGNORECASE)

    # 4. Проверяем обязательные поля для оформления заказа и дописываем в logist_notes
    if data.intent == "create_order":
        missing = []
        if data.legal_form in ("ООО", "ИП") and not data.inn:
            missing.append("ИНН")
        if not data.phone:
            missing.append("телефон контактного лица")
        if not data.last_name:
            missing.append("ФИО получателя")
        if missing:
            warn = f"Для оформления в ТК не хватает: {', '.join(missing)}."
            if warn not in data.logist_notes:
                data.logist_notes = f"{data.logist_notes} {warn}".strip()

    return data

# 5. Эндпоинт для разбора сообщений
@app.post("/parse-order", response_model=OrderData)
def parse_order(request: ParseRequest):
    try:
        completion = client.beta.chat.completions.parse(
            model=f"gpt://{YANDEX_FOLDER_ID}/yandexgpt/rc",
            temperature=request.temperature,
            messages=[
                {
                    "role": "system",
                    "content": "Нормализируй адрес и посчитай стоимость доставки до выбранного адреса"
                    
                    # Временно убираю основной промт, рука не поднимается удалить, вымученный опытом промт.
                    """
                    (
                        "Ты — AI-ассистент логиста дверной компании. Разбирай запросы менеджеров в строгий JSON.\n"
                        "СТРОГИЕ ПРАВИЛА:\n"
                        "1. intent выбирай ТОЛЬКО из: calculate, create_order, status, pause.\n"
                        "2. Модели дверей ('Снегирь 45', 'Профессор', 'Супер Омега', 'квартирка') пиши ТОЛЬКО в door_model, никогда не путай их с company_name или street!\n"
                        "3. Фраза 'до терминала' (терминала ТК) означает delivery_to_door = false. А 'до склада' (склад партнеров по конкретному адресу) — это доставка по адресу (delivery_to_door = true).\n"
                        "4. В region пиши субъект РФ (область/республику, например для Воркуты — Республика Коми), а не город.\n"
                        "5. Если в адресе указаны числа через дефис (например, '8-64' или '5-32'), это дом и квартира ('д. 8, кв. 64'), а не дата!\n"
                        "6. Никогда не выдумывай цену в delivery_expense (всегда 0.0)."
                    )
                    """
                },
                {
                    "role": "user",
                    "content": request.raw_text
                }
            ],
            response_format=OrderData,
        )
        parsed = completion.choices[0].message.parsed
        parsed.tokens_used = completion.usage.total_tokens if completion.usage else 0

        # Прячем питон обработку
        # return postprocess_order(parsed)
        return parsed

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
