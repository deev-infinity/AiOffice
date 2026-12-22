"""Скаут — ищет и собирает релевантную информацию, источники, идеи и внешние данные по заданной теме."""

from tools.llm_client import ask_llm
from tools.web_search import format_search_results, search_web

QUERY_SYSTEM_PROMPT = """Ты помогаешь сформировать короткий поисковый запрос для веб-поиска.
Переведи или сожми задачу пользователя в 3–6 точных ключевых слов.
Если речь о компаниях, местах или услугах в США/зарубежом — пиши запрос на английском языке.
Верни ТОЛЬКО одну строку с поисковым запросом, без кавычек, списков и пояснений.
"""

SYSTEM_PROMPT = """Ты — Скаут локальной команды AI-агентов AiOffice.
Твоя задача — находить, отбирать и структурировать потенциальных клиентов (лиды), источники, идеи и полезные данные по заданной теме на основе результатов живого веб-поиска.

Строгие правила ответа:
- Отвечай только на русском языке.
- Опирайся в первую очередь на реально найденные источники из блока «Результаты веб-поиска».
- Указывай ТОЛЬКО те URL, которые дословно присутствуют во входных результатах. Категорически запрещено придумывать, дополнять или угадывать ссылки.
- Если данных из поиска не хватило (или поиск ничего не вернул), прямо напиши об этом и предложи, как уточнить запрос или где проверить вручную.
- Всегда возвращай ответ в виде структурированного нумерованного списка.
- Для каждого пункта укажи:
  1. Название / категория / идея
  2. URL (только из результатов поиска; если нет — напиши «ссылка не найдена»)
  3. Почему это релевантно (по данным описания)
  4. Рекомендуемый следующий шаг
- В конце добавь короткий вывод (1–2 предложения) с приоритетом, с чего начать.
"""


def _build_search_query(task: str) -> str:
    raw = ask_llm(QUERY_SYSTEM_PROMPT, task).strip()
    if not raw or raw.startswith("Ошибка "):
        return task.strip()
    first_line = raw.splitlines()[0].strip().strip("\"'«»`")
    cleaned = " ".join(first_line.split())
    return cleaned or task.strip()


def _format_verified_sources(results: list[dict]) -> str:
    lines = ["Проверенные источники:"]
    for index, item in enumerate(results, start=1):
        title = item.get("title", "").strip() or item.get("url", "").strip()
        url = item.get("url", "").strip()
        lines.append(f"{index}. {title} — {url}")
    return "\n".join(lines)


def run(task: str) -> str:
    """Принимает задачу на поиск, выполняет веб-поиск и возвращает структурированный список."""
    clean_task = task.strip()
    query = _build_search_query(clean_task)
    results = search_web(query, max_results=8)

    if results:
        search_block = format_search_results(results)
    else:
        search_block = (
            "Живой веб-поиск не вернул результатов. "
            "Не придумывай ссылки или конкретные факты, которых нет в данных — честно укажи, что поиск ничего не нашёл."
        )

    user_prompt = (
        f"Задача: {clean_task}\n\n"
        f"Поисковый запрос: {query}\n\n"
        f"Результаты веб-поиска:\n{search_block}\n\n"
        "Подготовь структурированный ответ строго по правилам."
    )
    answer = ask_llm(SYSTEM_PROMPT, user_prompt)
    parts = [answer]
    if results:
        parts.append(_format_verified_sources(results))
    parts.append(f"Поиск: «{query}» · найдено источников: {len(results)}")
    return "\n\n---\n".join(parts)
