from datetime import date, datetime
from decimal import Decimal
from typing import Any, Optional
from uuid import uuid4

from sqlalchemy import (
    JSON,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from bank_analyzer_backend.database import Base

Money = Numeric(precision=18, scale=2, asdecimal=True)


def uuid_text() -> str:
    return str(uuid4())


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )


class User(TimestampMixin, Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uuid_text)
    display_name: Mapped[str] = mapped_column(String(120), nullable=False, default="Local user")

    accounts: Mapped[list["Account"]] = relationship(back_populates="user")
    corrections: Mapped[list["UserCorrection"]] = relationship(back_populates="user")


class Account(TimestampMixin, Base):
    __tablename__ = "accounts"
    __table_args__ = (Index("ix_accounts_user_institution", "user_id", "institution_name"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uuid_text)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    institution_name: Mapped[str] = mapped_column(String(160), nullable=False)
    account_name: Mapped[str | None] = mapped_column(String(160))
    masked_account_number: Mapped[str | None] = mapped_column(String(32))
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="COP")

    user: Mapped[User] = relationship(back_populates="accounts")
    statements: Mapped[list["Statement"]] = relationship(back_populates="account")
    transactions: Mapped[list["Transaction"]] = relationship(back_populates="account")


class Statement(TimestampMixin, Base):
    __tablename__ = "statements"
    __table_args__ = (
        Index("ix_statements_account_period", "account_id", "period_start", "period_end"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uuid_text)
    account_id: Mapped[str] = mapped_column(ForeignKey("accounts.id"), nullable=False, index=True)
    period_start: Mapped[date | None] = mapped_column(Date)
    period_end: Mapped[date | None] = mapped_column(Date)
    opening_balance: Mapped[Decimal | None] = mapped_column(Money)
    closing_balance: Mapped[Decimal | None] = mapped_column(Money)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="COP")
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="uploaded")

    account: Mapped[Account] = relationship(back_populates="statements")
    uploaded_files: Mapped[list["UploadedFile"]] = relationship(back_populates="statement")
    transactions: Mapped[list["Transaction"]] = relationship(back_populates="statement")
    validation_results: Mapped[list["ValidationResult"]] = relationship(back_populates="statement")
    generated_reports: Mapped[list["GeneratedReport"]] = relationship(back_populates="statement")
    processing_jobs: Mapped[list["ProcessingJob"]] = relationship(back_populates="statement")


class UploadedFile(TimestampMixin, Base):
    __tablename__ = "uploaded_files"
    __table_args__ = (UniqueConstraint("sha256", name="uq_uploaded_files_sha256"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uuid_text)
    statement_id: Mapped[str | None] = mapped_column(ForeignKey("statements.id"), index=True)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    stored_filename: Mapped[str] = mapped_column(String(255), nullable=False, unique=True)
    content_type: Mapped[str] = mapped_column(String(120), nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    size_bytes: Mapped[int] = mapped_column(nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="stored")

    statement: Mapped[Statement | None] = relationship(back_populates="uploaded_files")
    processing_jobs: Mapped[list["ProcessingJob"]] = relationship(back_populates="uploaded_file")


class Category(TimestampMixin, Base):
    __tablename__ = "categories"
    __table_args__ = (UniqueConstraint("name", "kind", name="uq_categories_name_kind"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uuid_text)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    kind: Mapped[str] = mapped_column(String(32), nullable=False)
    parent_id: Mapped[str | None] = mapped_column(ForeignKey("categories.id"))

    parent: Mapped[Optional["Category"]] = relationship(remote_side=[id])
    transactions: Mapped[list["Transaction"]] = relationship(back_populates="category")
    rules: Mapped[list["CategorizationRule"]] = relationship(back_populates="category")


class MerchantMapping(TimestampMixin, Base):
    __tablename__ = "merchant_mappings"
    __table_args__ = (
        UniqueConstraint("normalized_name", name="uq_merchant_mappings_normalized_name"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uuid_text)
    normalized_name: Mapped[str] = mapped_column(String(180), nullable=False)
    display_name: Mapped[str] = mapped_column(String(180), nullable=False)

    transactions: Mapped[list["Transaction"]] = relationship(back_populates="merchant_mapping")


class AiMerchantClassification(TimestampMixin, Base):
    __tablename__ = "ai_merchant_classifications"
    __table_args__ = (
        UniqueConstraint(
            "normalized_merchant",
            name="uq_ai_merchant_classifications_normalized_merchant",
        ),
        Index("ix_ai_merchant_classifications_category", "category"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uuid_text)
    normalized_merchant: Mapped[str] = mapped_column(String(180), nullable=False)
    merchant: Mapped[str] = mapped_column(String(180), nullable=False)
    category: Mapped[str] = mapped_column(String(120), nullable=False)
    subcategory: Mapped[str | None] = mapped_column(String(120))
    confidence: Mapped[Decimal] = mapped_column(Numeric(5, 4, asdecimal=True), nullable=False)
    ai_provider: Mapped[str] = mapped_column(String(40), nullable=False)
    ai_model: Mapped[str] = mapped_column(String(80), nullable=False)
    ai_version: Mapped[str] = mapped_column(String(80), nullable=False)
    prompt_version: Mapped[str] = mapped_column(String(80), nullable=False)
    raw_response: Mapped[str | None] = mapped_column(Text)


class Transaction(TimestampMixin, Base):
    __tablename__ = "transactions"
    __table_args__ = (
        Index("ix_transactions_statement_date", "statement_id", "transaction_date"),
        Index("ix_transactions_account_date", "account_id", "transaction_date"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uuid_text)
    statement_id: Mapped[str] = mapped_column(
        ForeignKey("statements.id"), nullable=False, index=True
    )
    account_id: Mapped[str] = mapped_column(ForeignKey("accounts.id"), nullable=False, index=True)
    category_id: Mapped[str | None] = mapped_column(ForeignKey("categories.id"), index=True)
    merchant_mapping_id: Mapped[str | None] = mapped_column(
        ForeignKey("merchant_mappings.id"),
        index=True,
    )
    transaction_date: Mapped[date | None] = mapped_column(Date, index=True)
    posting_date: Mapped[date | None] = mapped_column(Date)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    original_description: Mapped[str | None] = mapped_column(Text)
    debit_amount: Mapped[Decimal | None] = mapped_column(Money)
    credit_amount: Mapped[Decimal | None] = mapped_column(Money)
    amount: Mapped[Decimal] = mapped_column(Money, nullable=False)
    running_balance: Mapped[Decimal | None] = mapped_column(Money)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="COP")
    reference: Mapped[str | None] = mapped_column(String(120))
    source_page: Mapped[int | None] = mapped_column()
    extraction_confidence: Mapped[Decimal | None] = mapped_column(Numeric(5, 4, asdecimal=True))
    categorization_source: Mapped[str | None] = mapped_column(String(40))
    categorization_confidence: Mapped[Decimal | None] = mapped_column(Numeric(5, 4, asdecimal=True))
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="active")
    user_confirmed: Mapped[bool] = mapped_column(nullable=False, default=False)

    statement: Mapped[Statement] = relationship(back_populates="transactions")
    account: Mapped[Account] = relationship(back_populates="transactions")
    category: Mapped[Category | None] = relationship(back_populates="transactions")
    merchant_mapping: Mapped[MerchantMapping | None] = relationship(back_populates="transactions")
    splits: Mapped[list["TransactionSplit"]] = relationship(back_populates="transaction")
    corrections: Mapped[list["UserCorrection"]] = relationship(back_populates="transaction")


class CategorizationRule(TimestampMixin, Base):
    __tablename__ = "categorization_rules"
    __table_args__ = (Index("ix_categorization_rules_priority", "enabled", "priority"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uuid_text)
    category_id: Mapped[str] = mapped_column(
        ForeignKey("categories.id"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    rule_type: Mapped[str] = mapped_column(String(32), nullable=False)
    pattern: Mapped[str] = mapped_column(String(240), nullable=False)
    priority: Mapped[int] = mapped_column(nullable=False, default=100)
    enabled: Mapped[bool] = mapped_column(nullable=False, default=True)

    category: Mapped[Category] = relationship(back_populates="rules")


class TransactionSplit(TimestampMixin, Base):
    __tablename__ = "transaction_splits"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uuid_text)
    transaction_id: Mapped[str] = mapped_column(
        ForeignKey("transactions.id"), nullable=False, index=True
    )
    category_id: Mapped[str] = mapped_column(
        ForeignKey("categories.id"), nullable=False, index=True
    )
    amount: Mapped[Decimal] = mapped_column(Money, nullable=False)
    note: Mapped[str | None] = mapped_column(Text)

    transaction: Mapped[Transaction] = relationship(back_populates="splits")
    category: Mapped[Category] = relationship()


class ValidationResult(TimestampMixin, Base):
    __tablename__ = "validation_results"
    __table_args__ = (Index("ix_validation_results_statement_check", "statement_id", "check_name"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uuid_text)
    statement_id: Mapped[str] = mapped_column(
        ForeignKey("statements.id"), nullable=False, index=True
    )
    check_name: Mapped[str] = mapped_column(String(80), nullable=False)
    severity: Mapped[str] = mapped_column(String(24), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    difference_amount: Mapped[Decimal | None] = mapped_column(Money)

    statement: Mapped[Statement] = relationship(back_populates="validation_results")


class GeneratedReport(TimestampMixin, Base):
    __tablename__ = "generated_reports"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uuid_text)
    statement_id: Mapped[str] = mapped_column(
        ForeignKey("statements.id"), nullable=False, index=True
    )
    report_type: Mapped[str] = mapped_column(String(32), nullable=False)
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    sha256: Mapped[str | None] = mapped_column(String(64))

    statement: Mapped[Statement] = relationship(back_populates="generated_reports")


class UserCorrection(TimestampMixin, Base):
    __tablename__ = "user_corrections"
    __table_args__ = (
        Index("ix_user_corrections_transaction_field", "transaction_id", "field_name"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uuid_text)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    transaction_id: Mapped[str] = mapped_column(
        ForeignKey("transactions.id"), nullable=False, index=True
    )
    field_name: Mapped[str] = mapped_column(String(80), nullable=False)
    original_value: Mapped[str | None] = mapped_column(Text)
    corrected_value: Mapped[str | None] = mapped_column(Text)

    user: Mapped[User] = relationship(back_populates="corrections")
    transaction: Mapped[Transaction] = relationship(back_populates="corrections")


class ProcessingJob(TimestampMixin, Base):
    __tablename__ = "processing_jobs"
    __table_args__ = (
        Index("ix_processing_jobs_status_created", "status", "created_at"),
        Index("ix_processing_jobs_upload_type", "uploaded_file_id", "job_type", unique=True),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uuid_text)
    statement_id: Mapped[str | None] = mapped_column(ForeignKey("statements.id"), index=True)
    uploaded_file_id: Mapped[str | None] = mapped_column(
        ForeignKey("uploaded_files.id"), index=True
    )
    job_type: Mapped[str] = mapped_column(String(40), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="queued")
    error_code: Mapped[str | None] = mapped_column(String(80))
    error_message: Mapped[str | None] = mapped_column(Text)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    attempts: Mapped[int] = mapped_column(default=0, server_default="0")
    transaction_count: Mapped[int | None]
    result: Mapped[dict[str, Any] | None] = mapped_column(JSON(none_as_null=True), deferred=True)

    statement: Mapped[Statement | None] = relationship(back_populates="processing_jobs")
    uploaded_file: Mapped[UploadedFile | None] = relationship(back_populates="processing_jobs")
