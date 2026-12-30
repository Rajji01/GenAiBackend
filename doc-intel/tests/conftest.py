import pytest
from sqlalchemy.orm import Session

from doc_intel import db


@pytest.fixture()
def engine():
    return db.get_engine("sqlite:///:memory:")


@pytest.fixture()
def session(engine):
    with Session(engine) as s:
        yield s
