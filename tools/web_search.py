"""Инструмент бесплатного веб-поиска через библиотеку ddgs."""

import sys
import time

from ddgs import DDGS
from ddgs.exceptions import DDGSException, RatelimitException, TimeoutException

MAX_SNIPPET_LENGTH = 400
RETRY_DELAY_SECONDS = 2


def _clean_text(value: object) -> str:
    return " ".join(str(value or "").split()).strip()


def _truncate_snippet(text: str, limit: int = MAX_SNIPPET_LENGTH) -> str:
    if len(text) <= limit:
        return text
    return text[: limit - 1].rstrip() + "…"


def search_web(
    query: str,
    max_results: int = 8,
    region: str = "us-en",
    timeout: int = 15,
) -> list[dict]:
    """Ищет информацию в вебе через DDGS и возвращает очищенный список результатов."""
    clean_query = _clean_text(query)
    if not clean_query:
        return []

    raw_results: list[dict] | None = None
    last_error: Exception | None = None

    for attempt in range(2):
        try:
            with DDGS(timeout=timeout) as ddgs:
                raw_results = ddgs.text(
                    clean_query,
                    region=region,
                    max_results=max_results,
                    backend="auto",
                )
            break
        except (RatelimitException, TimeoutException, DDGSException, OSError, Exception) as exc:
            last_error = exc
            if attempt == 0:
                print(
                    f"[web_search] Ошибка поиска ({type(exc).__name__}), повтор через {RETRY_DELAY_SECONDS} с...",
                    file=sys.stderr,
                )
                time.sleep(RETRY_DELAY_SECONDS)

    if raw_results is None:
        print(
            f"[web_search] Поиск не удался для запроса '{clean_query}': {last_error}",
            file=sys.stderr,
        )
        return []

    seen_urls: set[str] = set()
    results: list[dict] = []

    for item in raw_results:
        url = _clean_text(item.get("href") or item.get("url"))
        if not url or url in seen_urls:
            continue
        seen_urls.add(url)

        title = _clean_text(item.get("title")) or url
        snippet = _truncate_snippet(_clean_text(item.get("body") or item.get("snippet")))
        results.append(
            {
                "title": title,
                "url": url,
                "snippet": snippet,
            }
        )

    return results


def format_search_results(results: list[dict]) -> str:
    """Форматирует найденные источники нумерованным списком для промпта модели."""
    if not results:
        return "Живой веб-поиск не вернул результатов."

    lines: list[str] = []
    for index, item in enumerate(results, start=1):
        title = item.get("title", "").strip() or "Без названия"
        url = item.get("url", "").strip()
        snippet = item.get("snippet", "").strip() or "Описание отсутствует."
        lines.append(f"{index}. {title}\n   URL: {url}\n   Описание: {snippet}")
    return "\n\n".join(lines)
