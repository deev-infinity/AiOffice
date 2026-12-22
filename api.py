"""Локальный FastAPI-сервер для управления командой AI-агентов AiOffice."""

from datetime import datetime
from pathlib import Path
import json
import threading
import time
import uuid
from typing import Callable

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from agents import (
    auditor,
    copywriter,
    designer,
    developer,
    orchestrator,
    process_manager,
    scout,
    trend_analyst,
)

DATA_DIR = Path(__file__).resolve().parent / "data"
HISTORY_FILE = DATA_DIR / "history.json"
HISTORY_LOCK = threading.Lock()


def _load_history() -> list[dict[str, object]]:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    if not HISTORY_FILE.exists():
        return []
    raw = HISTORY_FILE.read_text(encoding="utf-8").strip()
    if not raw:
        return []
    data = json.loads(raw)
    return data if isinstance(data, list) else []


def _save_history(items: list[dict[str, object]]) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    tmp_file = HISTORY_FILE.with_suffix(".tmp")
    tmp_file.write_text(
        json.dumps(items, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    tmp_file.replace(HISTORY_FILE)


def _extract_role(module) -> str:
    doc = (module.__doc__ or "").strip()
    if " — " in doc:
        return doc.split(" — ", 1)[1]
    return doc


AGENT_MODULES = [
    ("orchestrator", "Оркестратор", orchestrator),
    ("scout", "Скаут", scout),
    ("copywriter", "Копирайтер", copywriter),
    ("designer", "Дизайнер", designer),
    ("process_manager", "Менеджер по контролю процессов", process_manager),
    ("developer", "Разработчик кода", developer),
    ("auditor", "Аудитор", auditor),
    ("trend_analyst", "Аналитик трендов", trend_analyst),
]

AGENTS_REGISTRY: dict[str, dict[str, object]] = {
    agent_id: {
        "id": agent_id,
        "name": name,
        "role": _extract_role(module),
        "run": module.run,
    }
    for agent_id, name, module in AGENT_MODULES
}

app = FastAPI(title="AiOffice API", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


class RunRequest(BaseModel):
    agent: str = Field(..., min_length=1, description="Идентификатор агента")
    task: str = Field(..., min_length=1, description="Текст задачи для агента")


class PipelineRequest(BaseModel):
    task: str = Field(..., description="Общая задача для конвейера агентов")
    agents: list[str] = Field(
        default_factory=lambda: ["scout", "copywriter", "auditor"],
        description="Список идентификаторов агентов по порядку",
    )


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/agents")
def list_agents() -> list[dict[str, str]]:
    return [
        {
            "id": str(entry["id"]),
            "name": str(entry["name"]),
            "role": str(entry["role"]),
        }
        for entry in AGENTS_REGISTRY.values()
    ]


@app.post("/run")
def run_agent(payload: RunRequest) -> dict[str, object]:
    agent_id = payload.agent.strip()
    task = payload.task.strip()
    if not task:
        raise HTTPException(
            status_code=400,
            detail="Текст задачи не может быть пустым.",
        )

    entry = AGENTS_REGISTRY.get(agent_id)
    if entry is None:
        available = ", ".join(AGENTS_REGISTRY.keys())
        raise HTTPException(
            status_code=404,
            detail=f"Агент '{agent_id}' не найден. Доступные агенты: {available}.",
        )

    runner: Callable[[str], str] = entry["run"]  # type: ignore[assignment]
    started = time.perf_counter()
    result = runner(task)
    duration_sec = round(time.perf_counter() - started, 2)

    record: dict[str, object] = {
        "id": uuid.uuid4().hex,
        "timestamp": datetime.now().astimezone().isoformat(timespec="seconds"),
        "agent": agent_id,
        "agent_name": str(entry["name"]),
        "task": task,
        "result": result,
        "duration_sec": duration_sec,
    }

    with HISTORY_LOCK:
        history = _load_history()
        history.insert(0, record)
        _save_history(history)

    return record


@app.post("/pipeline")
def run_pipeline(payload: PipelineRequest) -> dict[str, object]:
    task = payload.task.strip()
    if not task:
        raise HTTPException(
            status_code=400,
            detail="Текст задачи для конвейера не может быть пустым.",
        )

    agent_ids = [agent_id.strip() for agent_id in payload.agents if agent_id.strip()]
    if not agent_ids:
        raise HTTPException(
            status_code=400,
            detail="Список агентов для конвейера не может быть пустым.",
        )

    missing = [agent_id for agent_id in agent_ids if agent_id not in AGENTS_REGISTRY]
    if missing:
        available = ", ".join(AGENTS_REGISTRY.keys())
        missing_str = ", ".join(missing)
        raise HTTPException(
            status_code=404,
            detail=f"Не найдены агенты: {missing_str}. Доступные агенты: {available}.",
        )

    pipeline_started = time.perf_counter()
    steps: list[dict[str, object]] = []
    combined_sections: list[str] = []
    agent_names: list[str] = []
    prev_name = ""
    prev_result = ""

    for index, agent_id in enumerate(agent_ids, start=1):
        entry = AGENTS_REGISTRY[agent_id]
        agent_name = str(entry["name"])
        runner: Callable[[str], str] = entry["run"]  # type: ignore[assignment]

        if index == 1:
            prompt = task
        else:
            prompt = (
                f"Исходная задача: {task}\n\n"
                f"Результат предыдущего шага ({prev_name}):\n{prev_result}\n\n"
                "Выполни свою часть работы с учётом этого контекста."
            )

        step_started = time.perf_counter()
        step_result = runner(prompt)
        step_duration = round(time.perf_counter() - step_started, 2)

        steps.append(
            {
                "agent": agent_id,
                "agent_name": agent_name,
                "result": step_result,
                "duration_sec": step_duration,
            }
        )
        combined_sections.append(
            f"## Шаг {index}: {agent_name} ({step_duration} с)\n\n{step_result}"
        )
        agent_names.append(agent_name)
        prev_name = agent_name
        prev_result = step_result

    total_duration = round(time.perf_counter() - pipeline_started, 2)
    combined_result = "\n\n---\n\n".join(combined_sections)
    pipeline_name = f"Конвейер: {' → '.join(agent_names)}"

    record: dict[str, object] = {
        "id": uuid.uuid4().hex,
        "timestamp": datetime.now().astimezone().isoformat(timespec="seconds"),
        "agent": "pipeline",
        "agent_name": pipeline_name,
        "task": task,
        "steps": steps,
        "result": combined_result,
        "duration_sec": total_duration,
    }

    with HISTORY_LOCK:
        history = _load_history()
        history.insert(0, record)
        _save_history(history)

    return record


@app.get("/history")
def get_history() -> list[dict[str, object]]:
    with HISTORY_LOCK:
        return _load_history()


@app.delete("/history/{item_id}")
def delete_history_item(item_id: str) -> dict[str, str]:
    with HISTORY_LOCK:
        history = _load_history()
        new_history = [item for item in history if str(item.get("id")) != item_id]
        if len(new_history) == len(history):
            raise HTTPException(
                status_code=404,
                detail=f"Запись истории '{item_id}' не найдена.",
            )
        _save_history(new_history)

    return {"status": "deleted", "id": item_id}
