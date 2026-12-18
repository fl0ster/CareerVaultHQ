BASE = "/api/cv-settings"

DEFAULTS = {"max_entries": 5, "min_entries": 3, "high_relevance": 0.6, "irrelevant_relevance": 0.25, "min_months": 3}


def test_starts_with_the_defaults_and_the_default_consent(client):
    body = client.get(BASE).json()
    assert body["rules"] == DEFAULTS
    assert body["defaults"] == DEFAULTS
    assert body["overridden"] == []
    assert body["consent_text"].startswith("I consent to the processing of my personal data")


def test_put_overrides_and_resets_rules(client):
    body = client.put(BASE, json={"consent_text": " Mine. ", "max_entries": 7, "high_relevance": 0.6}).json()
    assert body["consent_text"] == "Mine."
    assert body["rules"] == {**DEFAULTS, "max_entries": 7}
    # a value equal to its default is not an override
    assert body["overridden"] == ["max_entries"]
    assert client.get(BASE).json() == body

    body = client.put(BASE, json={"consent_text": ""}).json()
    assert body["consent_text"] == ""
    assert body["rules"] == DEFAULTS and body["overridden"] == []


def test_put_validates(client):
    assert client.put(BASE, json={"high_relevance": 1.5}).status_code == 422
    assert client.put(BASE, json={"max_entries": 0}).status_code == 422
    assert client.put(BASE, json={"min_entries": 6}).status_code == 422  # > default max of 5
    assert client.put(BASE, json={"irrelevant_relevance": 0.7}).status_code == 422  # > default high
    assert client.put(BASE, json={"min_entries": 6, "max_entries": 8}).status_code == 200


def test_personal_details_no_longer_touch_the_consent(client):
    client.put(BASE, json={"consent_text": "Kept."})
    client.put("/api/candidate-details", json={"first_name": "Jane", "consent_text": "Ignored."})
    assert client.get(BASE).json()["consent_text"] == "Kept."


def test_theme_defaults_to_classic_and_lists_every_theme(client):
    body = client.get(BASE).json()
    assert body["theme"] == "classic"
    keys = [t["key"] for t in body["themes"]]
    assert keys[0] == "classic" and len(keys) == 6
    assert all(t["label"] and t["description"] for t in body["themes"])


def test_put_sets_and_resets_the_theme(client, db_session):
    from app.models import CVSettings

    assert client.put(BASE, json={"theme": "elegant"}).json()["theme"] == "elegant"
    assert client.get(BASE).json()["theme"] == "elegant"
    # the default theme is stored as no choice at all, like a rule equal to its default
    assert client.put(BASE, json={"theme": "classic"}).json()["theme"] == "classic"
    assert db_session.query(CVSettings).one().theme is None
    assert client.put(BASE, json={"theme": "nope"}).status_code == 422


def test_trim_overlaps_defaults_on_and_can_be_turned_off(client):
    body = client.get(BASE).json()
    assert body["trim_overlaps"] is True and "trim_overlaps" not in body["rules"]
    assert client.put(BASE, json={"trim_overlaps": False}).json()["trim_overlaps"] is False
    assert client.get(BASE).json()["trim_overlaps"] is False
    assert client.put(BASE, json={}).json()["trim_overlaps"] is True


def test_photo_is_off_by_default_and_can_be_turned_on(client, db_session):
    from app.models import CVSettings

    assert client.get(BASE).json()["photo"] is False
    assert client.put(BASE, json={"photo": True}).json()["photo"] is True
    assert client.get(BASE).json()["photo"] is True
    assert db_session.query(CVSettings).one().photo is True
    assert client.put(BASE, json={"photo": False}).json()["photo"] is False
