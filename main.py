import os
import re
import json
from typing import Literal
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field
from openai import OpenAI


# 1. Загружаем ключи из .env
load_dotenv()
YANDEX_API_KEY = os.getenv("YANDEX_API_KEY")
YANDEX_FOLDER_ID = os.getenv("YANDEX_FOLDER_ID")
OUR_COMPANY = os.getenv("OUR_COMPANY", "ООО Тестовая Компания")
OUR_INN = os.getenv("OUR_INN", "6400000000")
OUR_CITY = os.getenv("OUR_CITY", "г. Саратов")
OUR_ADDRESS = os.getenv("OUR_ADDRESS", "г. Саратов, ул. Промышленная, д. 1")
OUR_CONTACT = os.getenv("OUR_CONTACT", "Лысенко Светлана")
OUR_PHONE = os.getenv("OUR_PHONE", "89001112233")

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
        description="Одно из 4 значений: 'calculate' (посчитать стоимость перевозки)," +
            "'create_order' (создать заявку на перевозку), " +
            "'status' (статус груза) или " +
            "'pause' (ожидание действия от человека)"
    )
    order_number: str = Field(
        description="Номер заказа маркетплейса"
    )
    legal_form: str = Field(
        description="Правовая форма получателя"
    )
    company_name: str = Field(
        description="Название юр.лица"
    )
    inn: str = Field(
        description="ИНН юр.лица"
    )
    last_name: str = Field(
        description="Фамилия"
    )
    first_name: str = Field(
        description="Имя"
    )
    middle_name: str = Field(
        description="Отчество"
    )
    phone: str = Field(
        description="Телефон контактного лица"
    )
    cargo_type: str = Field(
        description="Тип груза (двери, наличники, например)"
    )
    cargo_model: str = Field(
        description="Название модели товара"
    )
    quantity: int = Field(
        description="Количество единиц груза в заказе"
    )
    region: str = Field(
        description="Субъект РФ (область, республика, край)"
    )
    city: str = Field(
        description="Нормализованный населенный пункт"
    )
    street: str = Field(
        description="Улица, проспект, шоссе или СНТ"
    )
    house: str = Field(
        description="Номер дома, корпуса или участка"
    )
    delivery_to_door: bool = Field(
        description="True - (доставка до адреса клиента или склада партнеров).False - до терминала ТК"
    )
    delivery_expense: float = Field(
        description="Стоимость перевозки после подсчёта"
    )
    logist_notes: str = Field(
        description="Замечания логисту, заметки нейросети"
    )
    tokens_used: int = 0

class ParseRequest(BaseModel):
    raw_text: str
    temperature: float = 0.1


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
                    "content": (
                        "Ты — опытный специалист по транспортной логистике и координатор грузоперевозок. "
                        "Контекст работы: ты работаешь в компании по производству и поставке входных металлических дверей (модели «Снегирь», «Профессор», «Супер Омега», квартирные двери, термо двери и др.) по всей России из Саратова через транспортные компании (Байкал Сервис, ПЭК и др.). Каналы продажи - маркетплейсы, прямые продажи, сайт"
                        "Прочитай сообщение и определи, что нужно сделать: рассчитать стоимость перевозки, оформить заявку на перевозку, проверить статус груза в транспортной компании или поставить задачу на паузу. Если прислан только адрес без пояснений — это расчет стоимости. "
                        "Выдели данные получателя, контактный телефон, информацию о товаре и его количестве (не путай названия моделей дверей с фамилиями или компаниями). "
                        "Приведи адрес доставки к стандартному виду и отметь, нужна ли доставка до адреса или до терминала ТК (склад партнеров по конкретному адресу считается доставкой до адреса). "
                        "Если данных для оформления не хватает (для расчета ФИО, ИНН и телефон не требуются), адрес указан без номера дома/региона или доставка идет в закрытый город (ЗАТО, где нужен пропуск и невозможны ПРР) либо в отдаленный населенный пункт с редким развозом — обязательно предупреди об этом в заметках."
                    )


                },
                {
                     "role": "user",
                    "content": "Входные данные (JSON):\n" + json.dumps({
                        "our_company (наша компания — владелец бота; использовать как отправителя по умолчанию, если в сообщении не указан другой отправитель)": {
                            "name": OUR_COMPANY,
                            "inn": OUR_INN,
                            "city": OUR_CITY,
                            "address": OUR_ADDRESS,
                            "contact_person": OUR_CONTACT,
                            "phone": OUR_PHONE
                        },
                        "logistics_defaults (использовать по умолчанию, если в сообщении не указано иное)": {
                            "default_carrier": "Байкал Сервис",
                            "pickup_from_address": False,
                            "default_origin_terminal": "Ленинский"
                        },
                        "message": request.raw_text
                    }, ensure_ascii=False, indent=2)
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
