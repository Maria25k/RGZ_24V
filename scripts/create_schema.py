"""Создаёт таблицы БД. Запускается сервисом migrate: python -m scripts.create_schema"""

import sys
import time

from sqlalchemy import text
from sqlalchemy.exc import OperationalError

from app import models  # noqa: F401  (регистрирует модели в метаданных)
from app.database import Base, get_engine


def main(attempts: int = 10, delay: float = 2.0) -> int:
    engine = get_engine()
    for attempt in range(1, attempts + 1):
        try:
            with engine.connect() as conn:
                conn.execute(text("SELECT 1"))
            break
        except OperationalError as exc:
            print(f"БД недоступна (попытка {attempt}/{attempts}): {exc.orig}", flush=True)
            if attempt == attempts:
                return 1
            time.sleep(delay)
    Base.metadata.create_all(engine)  # checkfirst: повторный запуск безопасен
    print("Схема БД создана: " + ", ".join(sorted(Base.metadata.tables)), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
