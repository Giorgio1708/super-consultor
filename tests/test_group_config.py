import os
import tempfile

import pytest

# Apunta DB_PATH a un archivo temporal antes de importar el módulo
_tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
_tmp.close()
os.environ["DB_PATH"] = _tmp.name

from bot.group_config import get_consultant, init_db, list_groups, set_consultant


@pytest.fixture(autouse=True)
def fresh_db():
    init_db()
    yield


def test_get_consultant_unknown_group():
    assert get_consultant(-9999) is None


def test_set_and_get_consultant():
    set_consultant(-1001111111111, "consultor_juan")
    result = get_consultant(-1001111111111)
    assert result == "consultor_juan"


def test_set_strips_at_symbol():
    set_consultant(-1002222222222, "@consultor_maria")
    assert get_consultant(-1002222222222) == "consultor_maria"


def test_upsert_overwrites():
    set_consultant(-1003333333333, "primero")
    set_consultant(-1003333333333, "segundo")
    assert get_consultant(-1003333333333) == "segundo"


def test_list_groups():
    set_consultant(-1004444444444, "grupoa")
    set_consultant(-1005555555555, "grupob")
    groups = list_groups()
    ids = [g["group_id"] for g in groups]
    assert -1004444444444 in ids
    assert -1005555555555 in ids
