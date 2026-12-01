from careervault_scraper import generic
from careervault_scraper.sources._helpers import is_software_title, jobposting_page, parse_rss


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
