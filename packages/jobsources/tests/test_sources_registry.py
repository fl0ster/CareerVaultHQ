from careervault_jobsources.parse import parse_page
from careervault_jobsources.sources import discover_sources, get_available_sources, load_source
from tests.conftest import page, write_source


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


def test_parse_page_reads_fields_and_falls_back_to_text(sources_dir):
    module = load_source(write_source(sources_dir).stem)
    parsed = parse_page(module, page("Dev", "ACME"))
    assert (parsed.title, parsed.company, parsed.error) == ("Dev", "ACME", None)
    assert parsed.salary["min"] == 10000 and parsed.work_mode == "remote"
    assert parse_page(module, "BROKEN").error == "ValueError: no title"


def test_parse_page_translates_a_board_category_hook(sources_dir):
    path = write_source(sources_dir)
    path.write_text(
        path.read_text()
        + "\ndef parse_board_category(html):\n    return 'Kreatywne'\n"
        + "\nROLE_CATEGORY_ALIASES = {'kreatywne': 'creative'}\n"
    )
    parsed = parse_page(load_source("fake"), page("Java Developer", "ACME"))
    assert (parsed.role_category, parsed.role_category_raw) == ("creative", "Kreatywne")


def test_parse_page_without_a_hook_falls_back_to_the_title(sources_dir):
    module = load_source(write_source(sources_dir).stem)
    assert parse_page(module, page("QA Engineer", "ACME")).role_category == "qa"
    assert parse_page(module, page("Ślusarz", "ACME")).role_category == "other"


def test_a_broken_board_category_hook_does_not_fail_the_page(sources_dir):
    path = write_source(sources_dir)
    path.write_text(path.read_text() + "\ndef parse_board_category(html):\n    raise ValueError('boom')\n")
    parsed = parse_page(load_source("fake"), page("QA Engineer", "ACME"))
    assert (parsed.error, parsed.role_category, parsed.role_category_raw) == (None, "qa", "")
