from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from bank_analyzer_backend.ai_routes import router as ai_router
from bank_analyzer_backend.analytics_routes import router as analytics_router
from bank_analyzer_backend.categorization_routes import router as category_router
from bank_analyzer_backend.categorization_routes import rule_router
from bank_analyzer_backend.config import get_settings
from bank_analyzer_backend.errors import ApiErrorResponse, install_error_handlers
from bank_analyzer_backend.export_routes import router as export_router
from bank_analyzer_backend.extraction_routes import router as extraction_router
from bank_analyzer_backend.logging import configure_logging
from bank_analyzer_backend.recommendation_routes import router as recommendation_router
from bank_analyzer_backend.reconciliation_routes import router as reconciliation_router
from bank_analyzer_backend.review_routes import router as review_router
from bank_analyzer_backend.schemas import HealthResponse
from bank_analyzer_backend.transaction_routes import expense_router
from bank_analyzer_backend.transaction_routes import manual_router as income_router
from bank_analyzer_backend.transaction_routes import router as transaction_router
from bank_analyzer_backend.upload_routes import router as upload_router


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging(settings.log_level)
    application = FastAPI(
        title="Bank Statement Analyzer API",
        version="0.1.0",
        summary="Local-first bank statement analysis API.",
        responses={
            400: {"model": ApiErrorResponse},
            404: {"model": ApiErrorResponse},
            422: {"model": ApiErrorResponse},
            500: {"model": ApiErrorResponse},
        },
    )
    install_error_handlers(application)
    application.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:5173", "http://localhost:5174"],
        allow_methods=["*"],
        allow_headers=["*"],
    )
    application.include_router(ai_router)
    application.include_router(analytics_router)
    application.include_router(category_router)
    application.include_router(export_router)
    application.include_router(extraction_router)
    application.include_router(recommendation_router)
    application.include_router(reconciliation_router)
    application.include_router(review_router)
    application.include_router(rule_router)
    application.include_router(income_router)
    application.include_router(expense_router)
    application.include_router(transaction_router)
    application.include_router(upload_router)

    @application.get("/health", response_model=HealthResponse, tags=["system"])
    def health() -> HealthResponse:
        return HealthResponse(
            status="ok",
            service="bank-statement-analyzer",
            database="configured",
        )

    return application


app = create_app()
