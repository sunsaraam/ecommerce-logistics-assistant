import os
from dotenv import load_dotenv
from fastapi import FastAPI
from pydantic import BaseModel, Field
from openai import OpenAI

# 1. Загружаем ключи из скрытого файла .env
load_dotenv()
YANDEX_FOLDER_ID = os.getenv("YANDEX_FOLDER_ID")
YANDEX_API_KEY = os.getenv("YANDEX_API_KEY")

# 2. Создаем приложение FastAPI
app = FastAPI(
    title="Ассистент логиста e-commerce",
    description="Прототип API для разбора заказов, нормализации адресов и подготовки JSON для ТК и учетной таблицы"
)

# 3. Подключаемся к YandexGPT через OpenAI-совместимый API
client = OpenAI(
    base_url="https://ai.api.cloud.yandex.net/v1",
    api_key=YANDEX_API_KEY,
    default_headers={"OpenAI-Project": YANDEX_FOLDER_ID}
)

# 4. Эталонный JSON-контейнер с нормализованным адресом
class OrderData(BaseModel):
    order_number: str = Field(
        description="Номер заказа маркетплейса или пустая строка '', если заказ прямой без номера"
    )
    legal_form: str = Field(
        description="Правовая форма заказчика/получателя: 'Физ.лицо', 'ИП' или 'ООО'"
    )
    company_name: str = Field(
        description="Название компании без правовой формы (например, 'ФОРТИС' для ООО, 'ПЕТРОВ ПЕТР ПЕТРОВИЧ' для ИП) или пустая строка '', если Физ.лицо"
    )
    inn: str = Field(
        description="ИНН организации или ИП (10 или 12 цифр) или пустая строка '', если физлицо / не указан"
    )
    last_name: str = Field(
        description="Фамилия контактного лица для приемки груза (с заглавной буквы) или пустая строка '', если не указано"
    )
    first_name: str = Field(
        description="Имя контактного лица для приемки груза (с заглавной буквы) или пустая строка '', если не указано"
    )
    middle_name: str = Field(
        description="Отчество контактного лица для приемки груза (с заглавной буквы) или пустая строка '', если нет / не указано"
    )
    phone: str = Field(
        description="Телефон контактного лица строго 11 цифр начиная с 8 без плюса и пробелов (например, 89271234567) или пустая строка '', если не указан"
    )
    door_model: str = Field(
        description="Нормализованное название двери и коробки (например, BULDOORS TERMO Premium 1 (960 2050 L))"
    )
    article_1c: str = Field(
        description="Номер 1С (например, DvK00004962) или пустая строка '', если не указан"
    )
    region: str = Field(
        description="Нормализованный регион РФ (например, 'Республика Коми', 'Саратовская обл.') или пустая строка '', если невозможно определить"
    )
    city: str = Field(
        description="Нормализованный населенный пункт с типом (например, 'г. Воркута', 'г. Саратов', 'пгт. Светлый')"
    )
    street: str = Field(
        description="Нормализованные улица, проспект или название СНТ клиента (например, 'ул. Московская' или 'СНТ Вишенка'). Сохраняй ВСЕГДА, даже при доставке до терминала ТК"
    )
    house: str = Field(
        description="Номер дома, корпуса, строения или участка (например, 'д. 15', 'д. 10, корп. 2', 'уч. 57') или пустая строка '', если номер дома не указан"
    )
    delivery_to_door: bool = Field(
        description="По умолчанию True (доставка до адреса клиента). Ставить False только если клиент явно просит посчитать/везти 'до терминала ТК'"
    )
    delivery_income: float = Field(
        description="Сумма за доставку, оплаченная/заложенная клиентом заранее в рублях (только число, 0 если не указано)"
    )
    delivery_expense: float = Field(
        description="Фактический или расчетный расход компании на ТК в рублях (только число, 0 на этапе первичного разбора заказа)"
    )
    address_clarification: str = Field(
        description="Если адрес неоднозначный (населенный пункт есть в нескольких областях, например 'Ложка 25', или непонятно — город это или пригород без явного указания), напиши короткий вопрос для уточнения у менеджера. Если адрес однозначный или пригород указан явно — пустая строка ''"
    )


class OrderRequest(BaseModel):
    raw_text: str
    temperature: float = 0.1

# 5. Эндпоинт для разбора входящего сообщения
@app.post("/parse-order", response_model=OrderData)
def parse_order(request: OrderRequest):
    completion = client.beta.chat.completions.parse(
        model=f"gpt://{YANDEX_FOLDER_ID}/yandexgpt/rc",
        temperature=request.temperature,
        messages=[
            {
                "role": "system",
                "content": (
                    "Ты — ассистент логиста по дверям. Извлеки данные заказа строго по схеме. "
                    "Правила нормализации адреса: "
                    "1. Исправляй опечатки, сам определяй регион по крупному городу и приводи сокращения к стандарту ('г.', 'ул.', 'д.', 'СНТ', 'с.', 'п.'). "
                    "2. Если пригород, поселок или СНТ указаны явно (например, 'Саратов, п. Юбилейный, ул. Лесная') — принимай этот адрес без лишних вопросов (address_clarification = ''). "
                    "3. Если указан мелкий населенный пункт без области (например, 'Ложка 25'), который существует в нескольких регионах РФ, или есть сомнения между улицей в самом городе и одноименной улицей в пригороде — НЕ угадывай наугад, а запиши вежливый уточняющий вопрос в поле address_clarification. "
                    "4. НИКОГДА не записывай название компании в поля ФИО."
                )

            },
            {
                "role": "user",
                "content": request.raw_text
            }
        ],
        response_format=OrderData,
    )
    return completion.choices[0].message.parsed
