"""Локальный FastAPI-сервер для управления командой AI-агентов AiOffice."""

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
def run_agent(payload: RunRequest) -> dict[str, str]:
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
    result = runner(task)
    return {
        "agent": agent_id,
        "task": task,
        "result": result,
    }
