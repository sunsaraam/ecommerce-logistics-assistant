import json
from typing import Optional
from pydantic import BaseModel, Field
from openai import pydantic_function_tool

from rag.retriever import DoorRetriever

door_retriever = DoorRetriever()

class SearchDoorCatalogArgs(BaseModel):
    model: Optional[str] = Field(default=None, description="Серия или модель двери без слова 'дверь' (например, 'TERMO Premium 1', '90 PP', 'NEXT'). Null, если не указана.")
    height_mm: Optional[int] = Field(default=None, description="Высота дверного блока в миллиметрах (например, 2050 или 2400).")
    width_mm: Optional[int] = Field(default=None, description="Ширина дверного блока в миллиметрах (например, 860 или 960).")

def search_door_catalog(args: SearchDoorCatalogArgs, context: dict) -> str:
    params = [v for v in (args.model, args.height_mm, args.width_mm) if v is not None]
    matches = door_retriever.retrieve(*params)
    return json.dumps({"matches": matches}, ensure_ascii=False)

TOOL_DEF = pydantic_function_tool(
    SearchDoorCatalogArgs,
    name="search_door_catalog",
    description="Поиск модели двери в каталоге для получения габаритов упаковки и веса.",
)
