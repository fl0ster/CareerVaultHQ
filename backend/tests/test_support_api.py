"""The "Buy me a coffee" prompt: shown once, after the first accepted offer, then kept in the menu."""

URL = "/api/support"


def test_locked_until_an_offer_is_accepted(client):
    assert client.get(URL).json() == {"unlocked": False}


def test_only_the_first_acceptance_shows_the_popup(client):
    assert client.post(f"{URL}/offer-accepted").json() == {"show": True}
    assert client.get(URL).json() == {"unlocked": True}

    assert client.post(f"{URL}/offer-accepted").json() == {"show": False}
    assert client.get(URL).json() == {"unlocked": True}
