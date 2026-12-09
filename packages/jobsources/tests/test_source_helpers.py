from careervault_jobsources import generic
from careervault_jobsources.sources._helpers import (
    is_software_title,
    jobposting_page,
    jsonld_jobposting,
    next_data_props,
    parse_rss,
    script_json,
)

NEXT_PAGE = (
    "<html><head><script src='/app.js'></script>"
    "<SCRIPT type=\"application/json\" ID='__NEXT_DATA__'>"
    '{"props": {"pageProps": {"job": {"title": "Dev"}}}}</SCRIPT>'
    '<script id=serverApp-state type=application/json>{"/posting/1": {"title": "Dev"}}</script>'
    '<script id="broken">{not json</script>'
    '<script type="application/ld+json">'
    '{"@graph": [{"@type": "Organization"}, {"@type": "JobPosting", "title": "Dev"}]}'
    "</script></head><body></body></html>"
)


def test_script_json_finds_scripts_by_id_whatever_the_quoting():
    assert script_json(NEXT_PAGE, "serverApp-state") == {"/posting/1": {"title": "Dev"}}
    assert script_json(NEXT_PAGE, "broken") is None
    assert script_json(NEXT_PAGE, "missing") is None
    assert next_data_props(NEXT_PAGE) == {"job": {"title": "Dev"}}
    assert next_data_props("<html></html>") == {}


def test_jsonld_jobposting_looks_inside_graph():
    assert jsonld_jobposting(NEXT_PAGE) == {"@type": "JobPosting", "title": "Dev"}


def test_page_data_is_decoded_once_per_page():
    page = NEXT_PAGE + " "  # a page no other test has cached
    assert next_data_props(page) is next_data_props(page)
    assert jsonld_jobposting(page) is jsonld_jobposting(page)


def test_parse_rss_strips_namespaces_and_keeps_first_tag():
    xml = (
        '<rss xmlns:dc="http://purl.org/dc/elements/1.1/"><channel>'
        "<item><title> Dev </title><link>https://x/1</link><dc:creator>ACME</dc:creator>"
        "<category>a</category><category>b</category></item></channel></rss>"
    )
    assert parse_rss(xml) == [{"title": "Dev", "link": "https://x/1", "creator": "ACME", "category": "a"}]


def test_is_software_title():
    for title in ("Senior Backend Engineer", "Unity Developer", "iOS Dev", "QA Automation", "Data Engineer"):
        assert is_software_title(title), title
    for title in ("Account Executive", "Technical Recruiter", "Sales Engineer", "Office Manager", "Barista"):
        assert not is_software_title(title), title


def test_jobposting_page_is_parsed_by_generic():
    page = jobposting_page(
        {
            "title": "Dev </script>",
            "hiringOrganization": {"@type": "Organization", "name": "ACME"},
            "description": "<p>Build things</p>",
            "jobLocationType": "TELECOMMUTE",
        }
    )
    assert generic.parse_title(page) == "Dev </script>"
    assert generic.parse_company(page) == "ACME"
    assert "Build things" in generic.parse_description(page)
    assert generic.parse_work_mode(page) == "remote"
