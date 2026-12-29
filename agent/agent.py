import os
import json
from dotenv import load_dotenv
from openai import OpenAI

from agent.prompts import AGENT_SYSTEM_PROMPT
from agent.pii_guard import PIIGuard
from agent.session_manager import SessionManager
from agent.client_cards import ClientCardStore
from agent.tools import TOOLS_SCHEMA, TOOL_EXECUTORS
from agent.tools.helpers.loggers import log_agent_thought, log_system_error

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

pii_guard = PIIGuard()
session_manager = SessionManager()
card_store = ClientCardStore()

class LogisticsAgent:
    """AI-агент логиста с маскированием ПДн, сеансами по оператору и карточками клиентов."""

    def __init__(self, operator_id: str = "000", session_num: int | None = None):
        self.operator_id = operator_id
        self.session_num = session_num or session_manager.get_next_session_num(operator_id)
        self.session_tag = f"{self.operator_id}_{self.session_num}"
        self.vault: dict[str, str] = {}

    def ask(self, user_message: str, max_steps: int = 8) -> dict:
        try:
            # 1. Маскируем телефоны и ИНН на входе до отправки в YandexGPT
            masked_input, self.vault = pii_guard.mask_text(user_message, self.vault)

            # 2. Подгружаем историю текущей сессии (только обезличенную) и список открытых карточек
            history = session_manager.get_active_messages(self.operator_id, self.session_num)
            open_cards = card_store.list_open_cards_summary()
            cards_context = (
                f"\n\nАктивные карточки в data/clients_pending/:\n{json.dumps(open_cards, ensure_ascii=False)}"
                if open_cards
                else "\n\nАктивных карточек в data/clients_pending/ пока нет."
            )

            messages = [{"role": "system", "content": AGENT_SYSTEM_PROMPT + cards_context}]
            messages.extend(history)
            messages.append({"role": "user", "content": masked_input})

            called_tools = []
            total_tokens = 0
            tool_context = {"vault": self.vault, "session_tag": self.session_tag}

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

                # Если инструменты больше не требуются — финализируем ответ
                if not msg.tool_calls:
                    masked_reply = msg.content or ""
                    # Сохраняем обезличенную историю чата и лог мыслей ИИ с точностью до секунды
                    session_manager.save_active_messages(self.operator_id, self.session_num, messages[1:])
                    log_agent_thought(
                        operator_id=self.operator_id,
                        session_num=self.session_num,
                        masked_input=masked_input,
                        called_tools=called_tools,
                        reply=masked_reply,
                        tokens_used=total_tokens,
                    )

                    # Возвращаем человеку реальные телефоны/ИНН из локального сейфа
                    final_reply_for_human = pii_guard.unmask_text(masked_reply, self.vault)
                    return {
                        "reply": final_reply_for_human,
                        "called_tools": called_tools,
                        "tokens_used": total_tokens,
                    }

                # Выполняем вызванные агентом инструменты
                for tool_call in msg.tool_calls:
                    fn_name = tool_call.function.name
                    raw_args = json.loads(tool_call.function.arguments or "{}")

                    if fn_name in TOOL_EXECUTORS:
                        schema_cls, executor_fn = TOOL_EXECUTORS[fn_name]
                        validated_args = schema_cls(**raw_args)
                        tool_output = executor_fn(validated_args, tool_context)
                    else:
                        tool_output = json.dumps({"error": f"Неизвестный инструмент: {fn_name}"}, ensure_ascii=False)

                    called_tools.append({
                        "tool": fn_name,
                        "args": raw_args,
                        "output": json.loads(tool_output),
                    })
                    messages.append({
                        "role": "tool",
                        "tool_call_id": tool_call.id,
                        "content": tool_output,
                    })

            return {
                "reply": "Превышен лимит шагов агента.",
                "called_tools": called_tools,
                "tokens_used": total_tokens,
            }

        except Exception as e:
            log_system_error(self.operator_id, self.session_num, "agent.py", repr(e))
            raise

if __name__ == "__main__":
    # Интерактивный консольный режим оператора 000 (или авто-тест при вводе 'test')
    agent = LogisticsAgent(operator_id="000")
    print(f"=== Консоль логиста запущена (Оператор: {agent.operator_id}, Сессия: {agent.session_num}) ===")
    print("Введите запрос (или 'test' для прогона сценариев, 'exit' для выхода):\n")

    while True:
        user_text = input("Вы: ").strip()
        if not user_text:
            continue
        if user_text.lower() == "exit":
            break
        if user_text.lower() == "test":
            demo_queries = [
                "Подожди секунду, я уточню данные у клиента",
                "Проверь статус по заказу 0140445567-2032-1",
                "Обнови статусы всех активных перевозок",
                "Посчитай доставку до двери: Нижегородская обл., г. Саров, ул. Силкина, д. 15, дверь Прем 1 960 правая",
                "Оформить заявку: Воронежская обл., г. Воронеж, ул. Садовая, д. 4, получатель физ. лицо Морозова Анна, тел +7 920 444-55-66, дверь Профессор 2050 860 левая",
                "Да, подтверждаю оформление в Воронеж, отправляй",
            ]
            for q in demo_queries:
                print(f"\n>>> Запрос: {q}")
                out = agent.ask(q)
                print("Инструменты:", [t["tool"] for t in out["called_tools"]])
                print("Ответ:\n", out["reply"])
            break

        out = agent.ask(user_text)
        print(f"\n[Инструменты: {[t['tool'] for t in out['called_tools']]} | Токены: {out['tokens_used']}]")
        print(f"Бот:\n{out['reply']}\n")
