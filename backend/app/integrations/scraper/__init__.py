"""Client of the scraper service (``scraper/``): the job feed the app ingests."""

from app.integrations.scraper.client import ScraperClient, ScraperError, ScraperUnavailable, get_scraper

__all__ = ["ScraperClient", "ScraperError", "ScraperUnavailable", "get_scraper"]
