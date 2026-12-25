import os
import json
from dotenv import load_dotenv
from openai import OpenAI
from prompts import AGENT_SYSTEM_PROMPT
from agent.tools import TOOLS_SCHEMA, TOOL_EXECUTORS

load_dotenv()
YANDEX_API_KEY = os.getenv("YANDEX_API_KEY")
YANDEX_FOLDER_ID = os.getenv("YANDEX_FOLDER_ID")
YANDEX_BASE_URL = os.getenv("YANDEX_BASE_URL")
YANDEX_MODEL = os.getenv("YANDEX_MODEL")

client = OpenAI(
    base_url=YANDEX_BASE_URL,
    api_key=YANDEX_API_KEY,
    default_headers={"OpenAI-Project": YANDEX_FOLDER_ID},
)
MODEL_URI = f"gpt://{YANDEX_FOLDER_ID}/{YANDEX_MODEL}"

def run_agent(user_message: str, history: list[dict] | None = None, max_steps: int = 6) -> dict:
    """Запускает цикл Function Calling агента и возвращает итоговый ответ + список вызванных инструментов."""
    messages = [{"role": "system", "content": AGENT_SYSTEM_PROMPT}]
    if history:
        messages.extend(history)
    messages.append({"role": "user", "content": user_message})

    called_tools = []
    total_tokens = 0

    for _ in range(max_steps):
        response = client.chat.completions.create(
            model=MODEL_URI,
            temperature=0.1,
            messages=messages,
            tools=TOOLS_SCHEMA,
        )
        if response.usage:
            total_tokens += response.usage.total_tokens

        msg = response.choices[0].message
        messages.append(msg.model_dump(exclude_none=True))

        # Если модель не запрашивает вызов инструментов — возвращаем финальный ответ человеку
        if not msg.tool_calls:
            return {
                "reply": msg.content,
                "called_tools": called_tools,
                "tokens_used": total_tokens,
                "messages": messages[1:],  # сохраняем историю без системного промпта
            }

        # Выполняем каждый запрошенный агентом инструмент
        for tool_call in msg.tool_calls:
            fn_name = tool_call.function.name
            raw_args = json.loads(tool_call.function.arguments or "{}")

            if fn_name in TOOL_EXECUTORS:
                schema_cls, executor_fn = TOOL_EXECUTORS[fn_name]
                validated_args = schema_cls(**raw_args)
                tool_output = executor_fn(validated_args)
            else:
                tool_output = json.dumps({"error": f"Неизвестный инструмент: {fn_name}"}, ensure_ascii=False)

            called_tools.append({"tool": fn_name, "args": raw_args, "output": json.loads(tool_output)})
            messages.append({
                "role": "tool",
                "tool_call_id": tool_call.id,
                "content": tool_output,
            })

    return {
        "reply": "Превышен лимит шагов агента.",
        "called_tools": called_tools,
        "tokens_used": total_tokens,
        "messages": messages[1:],
    }

if __name__ == "__main__":
    scenarios = [
        "1. Пауза: Подожди секунду, я уточню ИНН у клиента",
        "2. Статус: Где сейчас груз для ООО ВЕКТОР по заказу 0140445567-2032-1?",
        "3. Расчёт + ЗАТО: Посчитай доставку до двери: Нижегородская обл., г. Саров, ул. Силкина, д. 15, дверь Прем 1",
        "4. Заявка (HITL): Оформить заявку: Пензенская обл., г. Заречный, пр-кт Мира 24, ИП Козлов Дмитрий ИНН 583801234567, тел +7 902 111-22-33, дверь 90 пп 960",
    ]
    for sc in scenarios:
        print("=" * 60)
        print(sc)
        res = run_agent(sc)
        print("Вызванные инструменты:", [t["tool"] for t in res["called_tools"]])
        print("Ответ агента:\n", res["reply"])
