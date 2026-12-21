import json
import os
import re
from transliterate import translit
from rapidfuzz import fuzz
from rank_bm25 import BM25Okapi

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(BASE_DIR, "data")

KB_FILES = [
    os.path.join(DATA_DIR, "doors_stock_termo.json"),
    os.path.join(DATA_DIR, "doors_custom_termo.json"),
    os.path.join(DATA_DIR, "doors_stock_apartment.json"),
    os.path.join(DATA_DIR, "doors_custom_apartment.json"),
]

STANDARD_WIDTHS = {"860", "960", "1000"}
STANDARD_HEIGHTS = {"2050", "2100"}


def normalize(text: str) -> str:
    """Единая фонетическая нормализация: кириллица -> латиница, 'кс' -> 'x', убираем дубли букв."""
    s = text.lower().replace("х", "x")
    s = translit(s, "ru", reversed=True)
    # Выравниваем типичные расхождения транслита и английского написания
    s = s.replace("ks", "x").replace("ts", "c").replace("w", "v").replace("'", "")
    # Схлопываем двойные согласные (pp -> p, ss -> s, rr -> r), чтобы опечатки не мешали
    s = re.sub(r"([a-z])\1+", r"\1", s)
    # Оставляем только буквы, цифры и пробелы
    s = re.sub(r"[^a-z0-9\s]", " ", s)
    return " ".join(s.split())


def load_catalog() -> list[dict]:
    items = []
    for fname in KB_FILES:
        if os.path.exists(fname):
            with open(fname, "r", encoding="utf-8") as f:
                for row in json.load(f):
                    search_blob = f"{row['model']} {row['box_h']} {row['box_w']} {row['slang']} {row['type']}"
                    items.append({
                        **row,
                        "source": os.path.basename(fname),
                        "norm_blob": normalize(search_blob),
                    })
    return items


def has_nonstandard_size(query: str) -> bool:
    nums = set(re.findall(r"\b\d{3,4}\b", query))
    return any(n not in STANDARD_WIDTHS and n not in STANDARD_HEIGHTS for n in nums)


def check_size_penalty(query: str, box_h: int, box_w: int) -> float:
    if has_nonstandard_size(query):
        return 1.0

    nums = set(re.findall(r"\b\d{3,4}\b", query))
    widths = nums & STANDARD_WIDTHS
    heights = nums & STANDARD_HEIGHTS

    penalty = 1.0
    if widths and str(box_w) not in widths:
        penalty *= 0.45
    if heights and str(box_h) not in heights:
        penalty *= 0.65
    return penalty


def search_top5(query: str, top_k: int = 5) -> list[dict]:
    catalog = load_catalog()
    q_norm = normalize(query)
    nonstandard = has_nonstandard_size(query)
    is_custom_query = nonstandard or any(
        w in q_norm.split() for w in ["zakaz", "zakaznoj", "pro", "ral", "z", "hogo", "next", "dvustvorchataja"]
    )

    tokenized_corpus = [doc["norm_blob"].split() for doc in catalog]
    bm25 = BM25Okapi(tokenized_corpus)
    bm25_scores = bm25.get_scores(q_norm.split())
    max_bm25 = max(bm25_scores) if max(bm25_scores) > 0 else 1.0

    results = []
    for idx, doc in enumerate(catalog):
        bm25_norm = bm25_scores[idx] / max_bm25
        # token_set_ratio проверяет наличие ВСЕХ слов запроса в карточке независимо от её длины
        fuzzy_val = fuzz.token_set_ratio(q_norm, doc["norm_blob"]) / 100.0
        doc_type = doc["type"].lower()

        if is_custom_query:
            type_bonus = 0.12 if ("заказн" in doc_type or "правило" in doc_type) else 0.0
        else:
            type_bonus = 0.06 if "складская" in doc_type else 0.0

        size_factor = check_size_penalty(query, doc["box_h"], doc["box_w"])
        total_score = round((0.45 * bm25_norm + 0.55 * fuzzy_val + type_bonus) * size_factor * 100, 1)

        results.append({
            "score": min(total_score, 100.0),
            "id": doc["id"],
            "model": doc["model"],
            "size": f"{doc['box_h']}x{doc['box_w']}",
            "pkg": f"{doc['pkg_h']}x{doc['pkg_w']}x{doc['pkg_d']} см",
            "weight_kg": doc["weight_kg"],
            "type": doc["type"],
            "slang": doc["slang"],
        })

    results.sort(key=lambda x: x["score"], reverse=True)
    return results[:top_k]


if __name__ == "__main__":
    test_queries = [
        "прем 1 960 в Самару",
        "90 пп панорама 860",
        "хого некст",
        "везем термик стекло 2400 в тулу",
    ]
    for q in test_queries:
        print(f"\n=== Запрос: {q} ===")
        for r in search_top5(q):
            print(f"[{r['score']}%] {r['model']} ({r['size']}) — {r['weight_kg']} кг")
