import os
import json
import csv
import urllib.request
import time
from dotenv import load_dotenv

EVAL_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_DIR = os.path.dirname(EVAL_DIR)

load_dotenv(os.path.join(PROJECT_DIR, ".env"))
API_URL = os.getenv("API_URL")

DATASET_PATH = os.path.join(EVAL_DIR, "test_dataset.json")
OUTPUT_DIR = os.path.join(EVAL_DIR, "Testing PROMT")
OUTPUT_FILE = os.path.join(OUTPUT_DIR, "Testing_PROMT_iter10.tsv")

with open(DATASET_PATH, "r", encoding="utf-8") as f:
    queries = json.load(f)

total_queries = len(queries)
parsed_results = []

print(f"Запускаю проверку {total_queries} запросов...\n")

for i, query in enumerate(queries, start=1):
    payload = json.dumps({"raw_text": query, "temperature": 0.1}).encode("utf-8")
    req = urllib.request.Request(
        API_URL,
        data=payload,
        headers={"Content-Type": "application/json"}
    )
    start_time = time.perf_counter()
    try:
        with urllib.request.urlopen(req) as response:
            raw_response = json.loads(response.read().decode("utf-8"))
            elapsed_ms = round((time.perf_counter() - start_time) * 1000)

            # Берём реальную структуру выбранной ветки route как есть (без смешивания полей)
            route_data = raw_response.get("route", raw_response) if isinstance(raw_response, dict) else {}
            test_record = {
                "ЗАПРОС (Входной текст)": query,
                **route_data,
                "latency_ms": elapsed_ms,
            }
            print(f"[{i}/{total_queries}] Успешно ({elapsed_ms} мс)")
    except Exception as e:
        test_record = {
            "ЗАПРОС (Входной текст)": query,
            "error": str(e),
        }
        print(f"[{i}/{total_queries}] Ошибка: {e}")

    parsed_results.append(test_record)

# Максимальное количество строк определяется самым длинным ответом (схема создания заявки)
max_rows = max((len(r) for r in parsed_results), default=0)

# Формируем заголовки тройками: [Поле Тест 1, Значение Тест 1, Разделитель 1, ...]
headers = []
for i in range(1, total_queries + 1):
    headers.extend([f"Поле (Тест {i})", f"Значение (Тест {i})", f"Разделитель {i}"])

# Заполняем таблицу построчно: у каждого теста свои реальные ключи, ниже — пустые ячейки
matrix_rows = []
for row_idx in range(max_rows):
    row_dict = {}
    for i, res in enumerate(parsed_results, start=1):
        items = list(res.items())
        if row_idx < len(items):
            field_name, field_val = items[row_idx]
            row_dict[f"Поле (Тест {i})"] = field_name
            row_dict[f"Значение (Тест {i})"] = field_val
        else:
            row_dict[f"Поле (Тест {i})"] = ""
            row_dict[f"Значение (Тест {i})"] = ""
        row_dict[f"Разделитель {i}"] = ""
    matrix_rows.append(row_dict)

os.makedirs(OUTPUT_DIR, exist_ok=True)
with open(OUTPUT_FILE, "w", encoding="utf-16", newline="") as f:
    writer = csv.DictWriter(f, fieldnames=headers, delimiter="\t")
    writer.writeheader()
    writer.writerows(matrix_rows)

print("\nГотово! Таблица с индивидуальной структурой каждого ответа сохранена в evaluation/Testing PROMT.")

times = [r["latency_ms"] for r in parsed_results if "latency_ms" in r]
if times:
    total_ms = sum(times)
    avg_ms = round(total_ms / len(times))
    print(f"Общее время: {total_ms} мс ({round(total_ms / 1000, 2)} сек) | Среднее: {avg_ms} мс")
