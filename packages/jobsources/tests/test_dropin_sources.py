"""The drop-in sources in the repository's ``sources/`` folder: the contract and their board
category hooks (label as the page states it, translated by ``role_category_for``)."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path
from types import ModuleType

import pytest

from careervault_jobsources.parse import role_category_of
from careervault_jobsources.sources import validate_source

SOURCES_DIR = Path(__file__).resolve().parents[3] / "sources"
KEYS = ("bulldogjob", "justjoin", "nofluffjobs", "pracuj_it")

pytestmark = pytest.mark.skipif(not SOURCES_DIR.is_dir(), reason="no sources/ folder next to the package")


def _load(key: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(f"dropin_test_{key}", SOURCES_DIR / f"{key}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _next_page(page_props: dict) -> str:
    data = json.dumps({"props": {"pageProps": page_props}})
    return f'<html><script id="__NEXT_DATA__" type="application/json">{data}</script></html>'


def _rsc_page(obj: dict) -> str:
    chunk = json.dumps("1:" + json.dumps(obj, separators=(",", ":")))[1:-1]  # compact, as the board sends it
    return f'<html><script>self.__next_f.push([1,"{chunk}"])</script></html>'


def _nfj_page(posting: dict) -> str:
    state = json.dumps({"/posting/ABC": posting})
    return f'<html><script id="serverApp-state" type="application/json">{state}</script></html>'


def _pracuj_page(categories: list) -> str:
    offer = {"attributes": {"jobTitle": "Kierowca", "categories": categories}, "sections": []}
    return _next_page({"dehydratedState": {"queries": [{"state": {"data": offer}}]}})


@pytest.mark.parametrize("key", KEYS)
def test_dropin_sources_follow_the_contract(key):
    module = _load(key)
    assert validate_source(module) == []
    assert module.MAX_PAGES == 10
    assert callable(module.parse_board_category)
    assert module.parse_board_category("<html></html>") == ""


def test_bulldogjob_board_category_is_the_first_role():
    module = _load("bulldogjob")
    page = _next_page({"data": {"job": {"position": "Scrum Master", "roles": ["scrum_master", "pm"]}}})
    assert module.parse_board_category(page) == "scrum master"
    assert role_category_of(module, page, "Scrum Master") == ("management", "scrum master")
    ai = _next_page({"data": {"job": {"position": "Computational Linguist", "roles": ["ai"]}}})
    assert role_category_of(module, ai, "Computational Linguist") == ("data", "ai")


def test_justjoin_board_category_is_the_category_key():
    module = _load("justjoin")
    page = _rsc_page({"offer": {"slug": "acme-pm", "title": "Delivery Manager", "category": {"key": "pm"}}})
    assert module.parse_board_category(page) == "pm"
    assert role_category_of(module, page, "Delivery Manager") == ("management", "pm")
    game = _rsc_page({"offer": {"slug": "acme-artist", "title": "3D Artist", "category": {"key": "game"}}})
    assert role_category_of(module, game, "3D Artist") == ("creative", "game")  # left to the title


def test_nofluffjobs_board_category_is_basics_category():
    module = _load("nofluffjobs")
    page = _nfj_page({"title": "Business Analyst", "basics": {"category": "businessAnalyst"}})
    assert module.parse_board_category(page) == "businessAnalyst"
    assert role_category_of(module, page, "Business Analyst") == ("management", "businessAnalyst")
    testing = _nfj_page({"title": "Tester", "basics": {"category": "testing"}})
    assert role_category_of(module, testing, "Tester") == ("qa", "testing")


def test_pracuj_board_category_is_the_top_level_category():
    module = _load("pracuj_it")
    child = {"id": 5031004, "name": "Kierowcy", "parent": {"id": 5031, "name": "Transport / Spedycja / Logistyka"}}
    page = _pracuj_page([child])
    assert module.parse_board_category(page) == "Transport / Spedycja / Logistyka"
    assert role_category_of(module, page, "Kierowca")[0] == "operations"
    assert module.parse_board_category(_pracuj_page([{"name": "Programming"}])) == "Programming"
    engineering = _pracuj_page([{"name": "Konstrukcja", "parent": {"name": "Inżynieria"}}])
    assert role_category_of(module, engineering, "Inżynier konstruktor")[0] == "other"
