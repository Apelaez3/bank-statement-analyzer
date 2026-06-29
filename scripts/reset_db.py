"""Reset the database: drops all tables and recreates them, then seeds default categories."""

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "apps" / "backend" / "src"))

from bank_analyzer_backend.database import Base, engine  # noqa: E402
from bank_analyzer_backend.models import *  # noqa: E402, F401, F403
from bank_analyzer_backend.default_categories import seed_default_categories, seed_default_rules  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402


def log(step: int, total: int, message: str) -> None:
    print(f"  [{step}/{total}] {message}")


def main() -> None:
    total_steps = 5
    start = time.time()

    print("\n🔄 Database Reset Script")
    print("=" * 40)

    log(1, total_steps, "Connecting to database...")
    db_url = str(engine.url)
    print(f"         Database: {db_url}")

    log(2, total_steps, "Dropping all existing tables...")
    tables = Base.metadata.sorted_tables
    print(f"         Tables to drop: {len(tables)}")
    for table in reversed(tables):
        print(f"           - {table.name}")
    Base.metadata.drop_all(engine)
    print("         ✓ All tables dropped")

    log(3, total_steps, "Creating fresh tables...")
    Base.metadata.create_all(engine)
    for table in tables:
        print(f"           + {table.name}")
    print(f"         ✓ {len(tables)} tables created")

    log(4, total_steps, "Seeding default categories...")
    with Session(engine) as session:
        cats = seed_default_categories(session)
        print(f"         ✓ {len(cats)} categories seeded")

        log(5, total_steps, "Seeding default categorization rules...")
        rules = seed_default_rules(session)
        print(f"         ✓ {len(rules)} rules seeded")

        session.commit()

    elapsed = time.time() - start
    print()
    print(f"✅ Database reset complete in {elapsed:.2f}s")
    print("=" * 40)
    print()


if __name__ == "__main__":
    main()
