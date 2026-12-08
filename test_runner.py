import json
import csv
import urllib.request
import time

API_URL = "http://127.0.0.1:8000/parse-order"

with open("test_dataset.json", "r", encoding="utf-8") as f:
    queries = json.load(f)

classic_rows = []
parsed_results = []

print(f"Запускаю проверку {len(queries)} запросов...\n")

for i, query in enumerate(queries, start=1):
    payload = json.dumps({"raw_text": query, "temperature": 0.1}).encode("utf-8")
    req = urllib.request.Request(
        API_URL,
        data=payload,
        headers={"Content-Type": "application/json"}
    )
    # Запускаем таймер для отслеживания времени обработки запроса
    start_time = time.perf_counter()
    try:
        with urllib.request.urlopen(req) as response:
            result_json = json.loads(response.read().decode("utf-8"))

            # Вписываем время в выдачу, что бы зафиксировать данные в таблице.
            elapsed_ms = round((time.perf_counter() - start_time) * 1000)
            result_json["latency_ms"] = elapsed_ms

            print(f"[{i}/{len(queries)}] Успешно ({elapsed_ms} мс)")

            formatted_result = json.dumps(result_json, ensure_ascii=False, indent=2)
    except Exception as e:
        result_json = {"error": str(e)}
        formatted_result = f"Ошибка: {e}"
        print(f"[{i}/{len(queries)}] Ошибка: {e}")

    classic_rows.append({"Запрос": query, "Результат": formatted_result})
    parsed_results.append(result_json)


# Сохраняем удобную матрицу для анализа (строки = поля JSON, столбцы = тесты)
headers = ["Поле JSON"] + [f"Тест {i}" for i in range(1, len(queries) + 1)]
matrix_rows = []

# Первая строка — сам текст запроса
query_row = {"Поле JSON": "ЗАПРОС (Входной текст)"}
for i, q in enumerate(queries, start=1):
    query_row[f"Тест {i}"] = q
matrix_rows.append(query_row)

# Остальные строки — каждое поле JSON по порядку
if parsed_results and isinstance(parsed_results[0], dict):
    for field_name in parsed_results[0].keys():
        row = {"Поле JSON": field_name}
        for i, res in enumerate(parsed_results, start=1):
            row[f"Тест {i}"] = res.get(field_name, "")
        matrix_rows.append(row)

output_file = "Testing PROMT/Testing_PROMT_iter5.tsv"
with open(output_file, "w", encoding="utf-16", newline="") as f:
    writer = csv.DictWriter(f, fieldnames=headers, delimiter="\t")
    writer.writeheader()
    writer.writerows(matrix_rows)


print("\nГотово! Создан фаил с результатами запроса в папке Testing PROMT.")

# Подсчитываем общее время и затраты на выполнение всех запросов
times = [r["latency_ms"] for r in parsed_results if "latency_ms" in r]
tokens = [r["tokens_used"] for r in parsed_results if "tokens_used" in r]
if times:
     print(f"Общее время: {sum(times)} мс ({round(sum(times)/1000, 2)} сек) | Среднее: {round(sum(times)/len(times))} мс | Всего токенов: {sum(tokens)}")

