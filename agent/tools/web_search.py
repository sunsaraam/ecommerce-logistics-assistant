import os
import json
import base64
import urllib.request
from typing import Optional
from pydantic import BaseModel, Field
from openai import pydantic_function_tool

YANDEX_API_KEY = os.getenv("YANDEX_API_KEY")
YANDEX_FOLDER_ID = os.getenv("YANDEX_FOLDER_ID")
SEARCH_API_URL = os.getenv("YANDEX_SEARCH_URL")

class CheckRouteRestrictionsArgs(BaseModel):
    city: str = Field(description="Название населённого пункта назначения без приставки г./п./с. (например, 'Саров', 'Воркута', 'Казань').")
    region: Optional[str] = Field(default=None, description="Субъект РФ (например, 'Нижегородская обл.').")
    delivery_to_door: bool = Field(default=True, description="True — доставка до двери/адреса, False — до терминала ТК.")

def _query_yandex_web(query_text: str) -> str:
    body = json.dumps({
        "query": {"searchType": "SEARCH_TYPE_RU", "queryText": query_text},
        "folderId": YANDEX_FOLDER_ID,
        "responseFormat": "FORMAT_XML",
    }).encode("utf-8")

    req = urllib.request.Request(
        SEARCH_API_URL,
        data=body,
        headers={
            "Authorization": f"Api-Key {YANDEX_API_KEY}",
            "Content-Type": "application/json",
        },
    )
    with urllib.request.urlopen(req, timeout=8) as resp:
        data = json.loads(resp.read().decode("utf-8"))
        raw_b64 = data.get("rawData", "")
        return base64.b64decode(raw_b64).decode("utf-8", errors="ignore")[:2500] if raw_b64 else ""

def check_route_restrictions(args: CheckRouteRestrictionsArgs, context: dict) -> str:
    city_clean = args.city.strip()
    if city_clean.lower() == "саратов":
        return json.dumps({
            "city": city_clean,
            "is_restricted": True,
            "risk": "same_city",
            "note": "Город получателя совпадает с городом отправителя (г. Саратов) — возможна доставка собственным транспортом.",
        }, ensure_ascii=False)

    search_query = f"{city_clean} {args.region or ''} ЗАТО пропуск терминал Байкал Сервис доставка"
    try:
        snippet_xml = _query_yandex_web(search_query)
        text_lower = snippet_xml.lower()
        is_zato = "зато" in text_lower or "закрытое административно-территориальное" in text_lower
        is_remote = "крайнего севера" in text_lower or "труднодоступ" in text_lower or "авиадоставка" in text_lower

        return json.dumps({
            "city": city_clean,
            "source": "Yandex Search API (Web)",
            "is_restricted": is_zato or is_remote,
            "is_zato": is_zato,
            "is_remote_area": is_remote,
            "web_evidence": snippet_xml[:600],
        }, ensure_ascii=False)
    except Exception as e:
        return json.dumps({
            "city": city_clean,
            "source": "web_search_fallback",
            "warning": f"Веб-поиск недоступен ({type(e).__name__}). Оцени статус города (ЗАТО Саров/Заречный/Северск, удалённость Усть-Нера/Воркута) по географическим знаниям.",
        }, ensure_ascii=False)

TOOL_DEF = pydantic_function_tool(
    CheckRouteRestrictionsArgs,
    name="check_route_restrictions",
    description="Поиск в интернете информации о городе назначения: проверка на ЗАТО (пропуск, запрет ПРР), удалённость и наличие терминала ТК.",
)
