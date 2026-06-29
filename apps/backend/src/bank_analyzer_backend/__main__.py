import uvicorn

from bank_analyzer_backend.config import get_settings


def main() -> None:
    settings = get_settings()
    uvicorn.run(
        "bank_analyzer_backend.main:app",
        host=settings.host,
        port=settings.port,
        reload=settings.reload,
    )


if __name__ == "__main__":
    main()
