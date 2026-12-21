import os
import re
import json
from retriever import retrieve_context
from typing import Literal
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field
from openai import OpenAI
from schemas import OrderData
from prompts import SYSTEM_PROMPT
from datetime import datetime

# Загружаем ключи из .env
load_dotenv()
YANDEX_API_KEY = os.getenv("YANDEX_API_KEY")
YANDEX_FOLDER_ID = os.getenv("YANDEX_FOLDER_ID")


OUR_COMPANY = os.getenv("OUR_COMPANY", "ООО Тестовая Компания")
OUR_INN = os.getenv("OUR_INN", "6400000000")
OUR_CITY = os.getenv("OUR_CITY", "г. Саратов")
OUR_ADDRESS = os.getenv("OUR_ADDRESS", "г. Саратов, ул. Промышленная, д. 1")
OUR_CONTACT = os.getenv("OUR_CONTACT", "Лысенко Светлана")
OUR_PHONE = os.getenv("OUR_PHONE", "89001112233")

# Создаем приложение FastAPI
app = FastAPI(title="AI-ассистент логиста")

# Подключаемся к YandexGPT через OpenAI-совместимый API
client = OpenAI(
    base_url="https://ai.api.cloud.yandex.net/v1",
    api_key=YANDEX_API_KEY,
    default_headers={"OpenAI-Project": YANDEX_FOLDER_ID}
)
models = client.models.list()
print(models.data)

class ParseRequest(BaseModel):
    raw_text: str
    temperature: float = 0.1


# Эндпоинт для разбора сообщений
@app.post("/parse-order", response_model=OrderData)
def parse_order(request: ParseRequest):
    try:
        retrieved_docs = retrieve_context(request.raw_text, top_k=3)
        rag_block = "\n".join([f"- [{d['id']}] {d['text']}" for d in retrieved_docs]) or "Подходящих записей в каталоге нет."

        completion = client.beta.chat.completions.parse(
            model=f"gpt://{YANDEX_FOLDER_ID}/yandexgpt/rc",
            temperature=request.temperature,
            messages=[
                {
                    "role": "system",
                    "content": SYSTEM_PROMPT

                },
                {
                    "role": "user",
                    "content": f"<retrieved_context>\n{rag_block}\n</retrieved_context>\n\nВходные данные (JSON):\n" + json.dumps({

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
        
        audit_entry = {
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "input_text": request.raw_text,
            "result": parsed.model_dump()
        }
        with open("audit_log.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps(audit_entry, ensure_ascii=False) + "\n")

        return parsed

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
