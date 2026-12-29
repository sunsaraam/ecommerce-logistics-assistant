import json
import os
import re
from multipledispatch import dispatch
from transliterate import translit
from rapidfuzz import fuzz
from rank_bm25 import BM25Okapi

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(BASE_DIR, "data")

STOCK_FILES = [
    os.path.join(DATA_DIR, "doors_stock_termo.json"),
    os.path.join(DATA_DIR, "doors_stock_apartment.json"),
]
CUSTOM_FILES = [
    os.path.join(DATA_DIR, "doors_custom_termo.json"),
    os.path.join(DATA_DIR, "doors_custom_apartment.json"),
]

STANDARD_WIDTHS = {860, 960, 1000}
STANDARD_HEIGHTS = {2050, 2100}
HEIGHT_THRESHOLD_MM = 1700


def normalize(text: str) -> str:
    """Переводит русский текст в единую латиницу (90 пп -> 90 p, некст -> next)."""
    s = text.lower().replace("х", "x")
    s = translit(s, "ru", reversed=True)
    s = s.replace("ks", "x").replace("ts", "c").replace("w", "v").replace("'", "")
    s = re.sub(r"([a-z])\1+", r"\1", s)
    s = re.sub(r"[^a-z0-9\s]", " ", s)
    return " ".join(s.split())


class DoorRetriever:
    def __init__(self):
        # Загружаем справочники в оперативную память один раз при старте
        self.stock_catalog = self._load_files(STOCK_FILES)
        self.custom_catalog = self._load_files(CUSTOM_FILES)

    def _load_files(self, files: list[str]) -> list[dict]:
        items = []
        for path in files:
            if os.path.exists(path):
                with open(path, "r", encoding="utf-8") as f:
                    for row in json.load(f):
                        blob = f"{row['model']} {row['slang']}"
                        row["norm_name"] = normalize(blob)
                        items.append(row)
        return items

    # 1. Ничего не передали (только город) -> твой стандартный дефолт
    @dispatch()
    def retrieve(self) -> list[dict]:
        return [{
            "score": 100.0,
            "model": "Стандартное место (по умолчанию)",
            "size": "не указан",
            "pkg": "220x120x20 см",
            "weight_kg": 95,
            "type": "дефолт логиста",
        }]

    # 2. Передали только название (строку)
    @dispatch(str)
    def retrieve(self, model: str) -> list[dict]:
        return self._search(model=model)

    # 3. Передали одно число (высота >= 1700 или ширина < 1700)
    @dispatch(int)
    def retrieve(self, dim: int) -> list[dict]:
        if dim >= HEIGHT_THRESHOLD_MM:
            return self._search(height=dim)
        return self._search(width=dim)

    # 4. Передали название и одно число
    @dispatch(str, int)
    def retrieve(self, model: str, dim: int) -> list[dict]:
        if dim >= HEIGHT_THRESHOLD_MM:
            return self._search(model=model, height=dim)
        return self._search(model=model, width=dim)

    # 5. Передали высоту и ширину (два числа)
    @dispatch(int, int)
    def retrieve(self, height: int, width: int) -> list[dict]:
        return self._search(height=height, width=width)

    # 6. Передали название, высоту и ширину (полный набор)
    @dispatch(str, int, int)
    def retrieve(self, model: str, height: int, width: int) -> list[dict]:
        return self._search(model=model, height=height, width=width)

    def _search(
        self,
        model: str | None = None,
        height: int | None = None,
        width: int | None = None,
        top_k: int = 3,
    ) -> list[dict]:
        is_custom = (width is not None and width not in STANDARD_WIDTHS) or (
            height is not None and height not in STANDARD_HEIGHTS
        )

        # Нестандарт -> только 2 заказных файла, стандарт -> все 4 файла
        catalog = list(self.custom_catalog if is_custom else self.stock_catalog + self.custom_catalog)

        # Приоритет размера для стандартных дверей
        if not is_custom:
            if width is not None:
                catalog = [d for d in catalog if d["box_w"] == width]
            if height is not None:
                catalog = [d for d in catalog if d["box_h"] == height]

        q_norm = normalize(model) if model else ""
        if "dobor" not in q_norm and "nalichnik" not in q_norm:
            catalog = [d for d in catalog if "комплектующ" not in d["type"].lower()]

        if not catalog:
            return []

        if not q_norm:
            return [
                {
                    "score": 80.0,
                    "model": d["model"],
                    "size": f"{d['box_h']}x{d['box_w']}",
                    "pkg": f"{d['pkg_h']}x{d['pkg_w']}x{d['pkg_d']} см",
                    "weight_kg": d["weight_kg"],
                    "type": d["type"],
                }
                for d in catalog[:top_k]
            ]

        corpus = [d["norm_name"].split() for d in catalog]
        bm25 = BM25Okapi(corpus)
        bm25_scores = bm25.get_scores(q_norm.split())
        max_bm25 = max(bm25_scores) if max(bm25_scores) > 0 else 1.0

        results = []
        for i, d in enumerate(catalog):
            bm25_part = max(bm25_scores[i], 0.0) / max_bm25
            fuzzy_part = fuzz.token_sort_ratio(q_norm, d["norm_name"]) / 100.0
            bonus = 0.05 if (not is_custom and "складская" in d["type"].lower()) else 0.0

            score = round((0.45 * bm25_part + 0.55 * fuzzy_part + bonus) * 100, 1)
            results.append({
                "score": min(score, 100.0),
                "model": d["model"],
                "size": f"{d['box_h']}x{d['box_w']}",
                "pkg": f"{d['pkg_h']}x{d['pkg_w']}x{d['pkg_d']} см",
                "weight_kg": d["weight_kg"],
                "type": d["type"],
            })

        results.sort(key=lambda x: x["score"], reverse=True)
        return [r for r in results[:top_k] if r["score"] >= 20.0]


if __name__ == "__main__":
    retriever = DoorRetriever()
    print("1. Пусто (только адрес):", retriever.retrieve())
    print("2. Только модель:", retriever.retrieve("прем 1"))
    print("3. Только ширина 960:", retriever.retrieve(960))
    print("4. Модель + нестандарт 2400:", retriever.retrieve("термик стекло", 2400))
    print("5. Сырой артикул 1С + размеры:", retriever.retrieve("90PP-2025-Панорама-ЧШагрВерБьянкЗерк", 2050, 860))

