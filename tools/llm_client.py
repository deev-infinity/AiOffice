"""Клиент для работы с локальной моделью Ollama через HTTP API."""

import os

import requests
from dotenv import load_dotenv

load_dotenv()

DEFAULT_OLLAMA_HOST = "http://localhost:11434"
DEFAULT_OLLAMA_MODEL = "qwen2.5:7b"
REQUEST_TIMEOUT_SECONDS = 300


def ask_llm(system_prompt: str, user_prompt: str) -> str:
    """Отправляет запрос в локальную Ollama (/api/chat) и возвращает текст ответа."""
    host = os.getenv("OLLAMA_HOST", DEFAULT_OLLAMA_HOST).strip().rstrip("/")
    model = os.getenv("OLLAMA_MODEL", DEFAULT_OLLAMA_MODEL).strip()
    url = f"{host}/api/chat"
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "stream": False,
    }

    try:
        response = requests.post(url, json=payload, timeout=REQUEST_TIMEOUT_SECONDS)
        response.raise_for_status()
        data = response.json()
        return data["message"]["content"].strip()
    except requests.exceptions.ConnectionError:
        return (
            f"Ошибка соединения: не удалось подключиться к Ollama по адресу {host}. "
            "Проверьте, что сервер Ollama запущен."
        )
    except requests.exceptions.Timeout:
        return (
            f"Ошибка таймаута: модель {model} не ответила за {REQUEST_TIMEOUT_SECONDS} сек. "
            "Попробуйте повторить запрос или проверить нагрузку на Ollama."
        )
    except requests.exceptions.HTTPError as exc:
        return f"Ошибка HTTP от Ollama ({exc}). Проверьте, что модель '{model}' загружена."
    except (ValueError, KeyError, TypeError) as exc:
        return f"Ошибка разбора ответа от Ollama: {exc}"
