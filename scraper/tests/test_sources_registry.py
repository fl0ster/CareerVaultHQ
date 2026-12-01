from careervault_scraper.catalog import sync_sources
from careervault_scraper.sources import discover_sources, get_available_sources, load_source
from careervault_scraper.store import Source
from tests.conftest import write_source


def test_builtin_sources_are_valid():
    infos = {info.key: info for info in discover_sources()}
    assert "skillshot" in infos
    assert {key: info.error for key, info in infos.items() if info.error} == {}
    for key in infos:
        domains = getattr(load_source(key), "DOMAINS", ())
        assert isinstance(domains, tuple) and all(isinstance(d, str) and d == d.lower() for d in domains), key


def test_drop_in_source_is_discovered(sources_dir):
    write_source(sources_dir, "example")
    assert "example" in get_available_sources()
    assert load_source("example").NAME == "Fake board"


def test_drop_in_replaces_builtin_and_reloads_on_change(sources_dir):
    path = write_source(sources_dir, "skillshot")
    assert load_source("skillshot").NAME == "Fake board"
    path.write_text(path.read_text().replace("Fake board", "Patched board"))
    assert load_source("skillshot").NAME == "Patched board"


def test_broken_drop_in_is_reported_not_raised(sources_dir):
    (sources_dir / "broken.py").write_text("raise RuntimeError('boom')\n")
    (sources_dir / "partial.py").write_text("NAME = 'Partial'\n")
    infos = {info.key: info for info in discover_sources()}
    assert "RuntimeError: boom" in infos["broken"].error
    assert "missing URL" in infos["partial"].error and "missing fetch_jobs()" in infos["partial"].error


def test_sync_marks_removed_modules(session, sources_dir):
    path = write_source(sources_dir, "gone")
    sync_sources(session)
    assert session.get(Source, "gone").module_error is None
    path.unlink()
    sync_sources(session)
    row = session.get(Source, "gone")
    assert row.module_error == Source.MODULE_MISSING
    assert row.health == Source.HEALTH_BROKEN
