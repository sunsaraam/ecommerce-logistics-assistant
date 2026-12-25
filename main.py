import os
import re
import json
from rag.retriever import DoorRetriever
from typing import Literal
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field
from openai import OpenAI
from schemas import SGRResponse, IntentRouter, ROUTES_MAP
from prompts import SYSTEM_PROMPT
from datetime import datetime

# Загружаем ключи из .env
load_dotenv()
YANDEX_API_KEY = os.getenv("YANDEX_API_KEY")
YANDEX_FOLDER_ID = os.getenv("YANDEX_FOLDER_ID")
YANDEX_BASE_URL = os.getenv("YANDEX_BASE_URL")
YANDEX_MODEL = os.getenv("YANDEX_MODEL")

DEFAULT_CARRIER = os.getenv("DEFAULT_CARRIER", "Байкал Сервис")
DEFAULT_ORIGIN_TERMINAL = os.getenv("DEFAULT_ORIGIN_TERMINAL", "Ленинский")

OUR_COMPANY = os.getenv("OUR_COMPANY", "ООО Тестовая Компания")
OUR_INN = os.getenv("OUR_INN", "6400000000")
OUR_CITY = os.getenv("OUR_CITY", "г. Саратов")
OUR_ADDRESS = os.getenv("OUR_ADDRESS", "г. Саратов, ул. Промышленная, д. 1")
OUR_CONTACT = os.getenv("OUR_CONTACT", "Лысенко Светлана")
OUR_PHONE = os.getenv("OUR_PHONE", "89001112233")

# Создаем приложение FastAPI
app = FastAPI(title="AI-ассистент логиста")
retriever = DoorRetriever()

# Подключаемся к YandexGPT через OpenAI-совместимый API
client = OpenAI(
    base_url=YANDEX_BASE_URL,
    api_key=YANDEX_API_KEY,
    default_headers={"OpenAI-Project": YANDEX_FOLDER_ID}
)

class ParseRequest(BaseModel):
    raw_text: str
    temperature: float = 0.1

# Эндпоинт для разбора сообщений
@app.post("/parse-order", response_model=SGRResponse)
def parse_order(request: ParseRequest):
    try:
        # ШАГ 1: Определяем intent И параметры двери за один лёгкий вызов
        router_resp = client.beta.chat.completions.parse(
            model=f"gpt://{YANDEX_FOLDER_ID}/{YANDEX_MODEL}",
            temperature=0.1,
            messages=[
                {
                    "role": "system",
                    "content": (
                        f"{SYSTEM_PROMPT}\n\n"
                        "На Шаге 1 определи intent и дополнительно извлеки из текста модель/тип двери "
                        "(или null, если груз не дверь / не указан) и её размеры в миллиметрах "
                        "(height_mm, width_mm, игнорируя коды цветов RAL и год выпуска)."
                    )
                },
                {"role": "user", "content": request.raw_text}
            ],
            response_format=IntentRouter,
        )
        router_data = router_resp.choices[0].message.parsed
        chosen_intent = router_data.intent
        router_tokens = router_resp.usage.total_tokens if router_resp.usage else 0

        # Если нужно считать или оформлять — ищем дверь в каталоге через нужный @dispatch
        if chosen_intent in ("create_order", "calculate"):
            args = [val for val in (router_data.model, router_data.height_mm, router_data.width_mm) if val is not None]
            retrieved_docs = retriever.retrieve(*args)
            rag_block = "\n".join(
                [f"- {d['model']} ({d['size']}, упаковка {d['pkg']}, вес {d['weight_kg']} кг) — {d['type']}" for d in retrieved_docs]
            ) or "Подходящих записей в каталоге нет."
        else:
            rag_block = "Поиск по каталогу дверей для данного запроса не требуется."

        # ШАГ 2: Открываем ТОЛЬКО одну схему под выбранный intent (остальные ветки для модели закрыты)
        target_schema = ROUTES_MAP[chosen_intent]

        payload = json.dumps({
            "our_company (наша компания — владелец бота; использовать как отправителя по умолчанию, если в сообщении не указан другой отправитель)": {
                "name": OUR_COMPANY,
                "inn": OUR_INN,
                "city": OUR_CITY,
                "address": OUR_ADDRESS,
                "contact_person": OUR_CONTACT,
                "phone": OUR_PHONE
            },
            "logistics_defaults (использовать по умолчанию, если в сообщении не указано иное)": {
                "default_carrier": DEFAULT_CARRIER,
                "pickup_from_address": False,
                "default_origin_terminal": DEFAULT_ORIGIN_TERMINAL
            },
            "message": request.raw_text
        }, ensure_ascii=False, indent=2)

        completion = client.beta.chat.completions.parse(
            model=f"gpt://{YANDEX_FOLDER_ID}/{YANDEX_MODEL}",
            temperature=request.temperature,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": f"<retrieved_context>\n{rag_block}\n</retrieved_context>\n\nВходные данные (JSON):\n{payload}"}
            ],
            response_format=target_schema,
        )

        route_obj = completion.choices[0].message.parsed
        parsed = SGRResponse(route=route_obj)
        main_tokens = completion.usage.total_tokens if completion.usage else 0
        tokens_used = router_tokens + main_tokens
   

        # Прячем питон обработку
        # return postprocess_order(parsed)
        
        audit_entry = {
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "tokens_used": tokens_used,
            "input_text": request.raw_text,
            "result": parsed.model_dump()
        }
        with open(os.path.join("evaluation", "audit_log.jsonl"), "a", encoding="utf-8") as f:
            f.write(json.dumps(audit_entry, ensure_ascii=False) + "\n")

        return parsed

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
