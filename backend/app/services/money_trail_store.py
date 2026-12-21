"""Read and atomically replace ordered Money Trail transaction snapshots."""

from fastapi import HTTPException
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from app.models import MoneyTrailTransaction
from app.services.money_trail_service import (
    DEFAULT_CASE_ID,
    DEFAULT_TRANSACTIONS,
)
from app.services.persistence import MoneyTrailCaseRecord, money_trail_session


def load_transactions(case_id: str) -> list[MoneyTrailTransaction]:
    with money_trail_session() as session:
        record = session.get(MoneyTrailCaseRecord, case_id)
        if record is not None:
            rows = record.transactions
        elif case_id == DEFAULT_CASE_ID:
            rows = DEFAULT_TRANSACTIONS
        else:
            raise HTTPException(404, "Money Trail case not found")
        return [MoneyTrailTransaction.model_validate(row) for row in rows]


def save_transactions(case_id: str, rows: list[MoneyTrailTransaction]) -> None:
    with money_trail_session() as session:
        insert = sqlite_insert if session.get_bind().dialect.name == "sqlite" else pg_insert
        statement = insert(MoneyTrailCaseRecord).values(
            case_id=case_id,
            transactions=[row.model_dump(mode="json") for row in rows],
        )
        session.execute(statement.on_conflict_do_update(
            index_elements=[MoneyTrailCaseRecord.case_id],
            set_={"transactions": statement.excluded.transactions},
        ))
