"""Скаут — ищет и собирает релевантную информацию, источники, идеи и внешние данные по заданной теме."""

import re

from tools.llm_client import ask_llm
from tools.web_search import format_search_results, search_web

QUERY_SYSTEM_PROMPT = """Ты помогаешь сформировать короткий поисковый запрос для реального поисковика (DuckDuckGo/Google).
Правила:
- Переведи и сожми задачу пользователя в 2–5 простых ключевых слов на английском языке.
- КАТЕГОРИЧЕСКИ ЗАПРЕЩЕНО включать отрицания и фразы вроде: "no website", "without website", "without a website", "need website", "who need", "missing website", "looking for", "need a site".
- Если ищутся локальные компании или бизнесы — формируй запрос вида: "<ниша или тип бизнеса> <город/район> yelp" или "<ниша> <город> directory" (например: "local businesses Brooklyn yelp" или "plumbers Brooklyn directory").
- Убери числа вроде "10" или "find 10".
- Верни ТОЛЬКО одну строку с поисковым запросом, без кавычек, списков и пояснений.
"""

FALLBACK_QUERY_SYSTEM_PROMPT = """Первый поисковый запрос ничего не нашёл.
Сделай его максимально общим и коротким: ровно 2–3 простых слова на английском языке (например: "Brooklyn small businesses" или "Brooklyn business directory").
БЕЗ отрицаний, цифр и фраз вроде "no website" или "need website".
Верни ТОЛЬКО одну строку с запросом, без кавычек и пояснений.
"""

SYSTEM_PROMPT = """Ты — Скаут локальной команды AI-агентов AiOffice.
Твоя задача — находить, отбирать и структурировать потенциальных клиентов (лиды), источники, идеи и полезные данные по заданной теме на основе результатов живого веб-поиска.

Строгие правила ответа:
- Пиши ответ ТОЛЬКО на русском языке. Латиницу используй исключительно для названий компаний, URL и английских терминов; любые иероглифы и другие алфавиты строго запрещены.
- Опирайся в первую очередь на реально найденные источники из блока «Результаты веб-поиска».
- Указывай ТОЛЬКО те URL, которые дословно присутствуют во входных результатах. Категорически запрещено придумывать, дополнять или угадывать ссылки.
- Не дублируй одинаковые пункты. Если уникальных данных меньше, чем просил пользователь — верни только реальные уникальные пункты и честно отметь нехватку.
- Всегда возвращай ответ в виде структурированного нумерованного списка.
- Для каждого пункта укажи:
  1. Название / категория / идея
  2. URL (только из результатов поиска; если нет — напиши «ссылка не найдена»)
  3. Почему это релевантно (по данным описания)
  4. Рекомендуемый следующий шаг
- В конце добавь короткий вывод (1–2 предложения) с приоритетом, с чего начать.
"""

FORBIDDEN_QUERY_PATTERNS = [
    r"\bwho\s+need(?:s)?\s+a?\s*(?:web\s*)?sites?\b",
    r"\bwho\s+don'?t\s+have\s+a?\s*(?:web\s*)?sites?\b",
    r"\bwithout\s+a?\s*(?:web\s*)?sites?\b",
    r"\bno\s+(?:web\s*)?sites?\b",
    r"\bneed(?:s|ing)?\s+a?\s*(?:web\s*)?sites?\b",
    r"\bwho\s+need(?:s)?\b",
    r"\bmissing\s+a?\s*(?:web\s*)?sites?\b",
    r"\bdon'?t\s+have\s+a?\s*(?:web\s*)?sites?\b",
    r"\bfind\s+\d+\b",
]


def _sanitize_query(raw: str) -> str:
    first_line = raw.splitlines()[0].strip().strip("\"'«»`")
    cleaned = first_line
    for pattern in FORBIDDEN_QUERY_PATTERNS:
        cleaned = re.sub(pattern, " ", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"[^\w\s-]", " ", cleaned)
    cleaned = " ".join(cleaned.split())
    return cleaned


def _build_search_query(task: str, system_prompt: str = QUERY_SYSTEM_PROMPT) -> str:
    raw = ask_llm(system_prompt, task).strip()
    if not raw or raw.startswith("Ошибка "):
        return ""
    return _sanitize_query(raw)


def _format_verified_sources(results: list[dict]) -> str:
    lines = ["Проверенные источники:"]
    for index, item in enumerate(results, start=1):
        title = item.get("title", "").strip() or item.get("url", "").strip()
        url = item.get("url", "").strip()
        lines.append(f"{index}. {title} — {url}")
    return "\n".join(lines)


def _build_empty_results_response(tried_queries: list[str]) -> str:
    queries_lines = "\n".join(f"- `{q}`" for q in tried_queries)
    return (
        "Живой веб-поиск не вернул ни одного источника, поэтому список не сформирован.\n\n"
        f"**Проверенные запросы:**\n{queries_lines}\n\n"
        "**Почему ничего не нашлось:**\n"
        "Поисковики плохо обрабатывают слишком узкие условия и отрицания (например, «у кого нет сайта»), "
        "либо сработал временный лимит поисковой выдачи.\n\n"
        "**Какие запросы сработают лучше:**\n"
        "1. «Найди каталоги локальных бизнесов в Бруклине (Yelp, YellowPages, Chamber of Commerce)»\n"
        "2. «Найди стоматологии / автосервисы / сантехников в Бруклине на Yelp»\n"
        "3. «Найди малый бизнес в районе Williamsburg, Brooklyn (directory)»"
    )


def run(task: str) -> str:
    """Принимает задачу на поиск, выполняет веб-поиск и возвращает структурированный список."""
    clean_task = task.strip()
    tried_queries: list[str] = []

    primary_query = _build_search_query(clean_task, QUERY_SYSTEM_PROMPT) or clean_task
    tried_queries.append(primary_query)
    results = search_web(primary_query, max_results=8)

    if not results:
        fallback_prompt = (
            f"Исходная задача: {clean_task}\n"
            f"Неудачный запрос: {primary_query}\n\n"
            "Сформулируй максимально общий запасной запрос из 2–3 английских слов."
        )
        fallback_query = _build_search_query(fallback_prompt, FALLBACK_QUERY_SYSTEM_PROMPT)
        if fallback_query and fallback_query.lower() != primary_query.lower():
            tried_queries.append(fallback_query)
            results = search_web(fallback_query, max_results=8)

    queries_label = " → ".join(f"«{q}»" for q in tried_queries)
    footer = f"Поиск: {queries_label} · найдено источников: {len(results)}"

    if not results:
        empty_answer = _build_empty_results_response(tried_queries)
        return f"{empty_answer}\n\n---\n{footer}"

    used_query = tried_queries[-1]
    search_block = format_search_results(results)
    user_prompt = (
        f"Задача: {clean_task}\n\n"
        f"Поисковый запрос: {used_query}\n\n"
        f"Результаты веб-поиска:\n{search_block}\n\n"
        "Подготовь структурированный ответ строго по правилам."
    )
    answer = ask_llm(SYSTEM_PROMPT, user_prompt)
    return "\n\n---\n".join([answer, _format_verified_sources(results), footer])
