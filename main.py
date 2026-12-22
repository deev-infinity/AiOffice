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

AGENTS = [
    orchestrator,
    scout,
    copywriter,
    designer,
    process_manager,
    developer,
    auditor,
    trend_analyst,
]


def main() -> None:
    print("Команда AI-агентов AiOffice:")
    for index, agent in enumerate(AGENTS, start=1):
        role = (agent.__doc__ or "").strip()
        status = "run() доступен" if callable(getattr(agent, "run", None)) else "run() отсутствует"
        print(f"{index}. {role} [{status}]")


if __name__ == "__main__":
    main()
