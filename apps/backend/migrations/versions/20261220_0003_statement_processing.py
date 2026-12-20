"""Persist statement processing attempts and results."""

import sqlalchemy as sa
from alembic import op

revision = "20261220_0003"
down_revision = "20260628_0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "processing_jobs", sa.Column("attempts", sa.Integer(), nullable=False, server_default="0")
    )
    op.add_column("processing_jobs", sa.Column("transaction_count", sa.Integer()))
    op.add_column("processing_jobs", sa.Column("result", sa.JSON(none_as_null=True)))
    op.create_index(
        "ix_processing_jobs_upload_type",
        "processing_jobs",
        ["uploaded_file_id", "job_type"],
        unique=True,
    )
    op.execute("""
        UPDATE processing_jobs
        SET status = 'completed',
            statement_id = (SELECT f.statement_id FROM uploaded_files f
                            WHERE f.id = processing_jobs.uploaded_file_id),
            completed_at = (SELECT f.updated_at FROM uploaded_files f
                            WHERE f.id = processing_jobs.uploaded_file_id),
            transaction_count = (SELECT count(*) FROM transactions t
                                 JOIN uploaded_files f ON f.statement_id = t.statement_id
                                 WHERE f.id = processing_jobs.uploaded_file_id)
        WHERE job_type = 'statement_processing' AND EXISTS (
            SELECT 1 FROM uploaded_files f
            WHERE f.id = processing_jobs.uploaded_file_id AND f.statement_id IS NOT NULL
        )
    """)
    op.execute("""
        UPDATE processing_jobs
        SET status = 'failed', error_code = 'legacy_upload',
            error_message = 'This PDF was saved before background processing. Retry to import it.'
        WHERE job_type = 'statement_processing' AND status = 'queued'
    """)


def downgrade() -> None:
    op.drop_index("ix_processing_jobs_upload_type", table_name="processing_jobs")
    op.drop_column("processing_jobs", "result")
    op.drop_column("processing_jobs", "transaction_count")
    op.drop_column("processing_jobs", "attempts")
