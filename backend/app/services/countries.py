"""Telling the country of a location written as one text ("Warsaw, Poland")."""

from __future__ import annotations

import unicodedata

# As the frontend's picker names them (frontend/src/places/countries.ts). Georgia is left out:
# "Atlanta, Georgia" is not in it.
COUNTRIES = (
    "Afghanistan|Albania|Algeria|Andorra|Angola|Antigua & Barbuda|Argentina|Armenia|Australia|"
    "Austria|Azerbaijan|Bahamas|Bahrain|Bangladesh|Barbados|Belarus|Belgium|Belize|Benin|"
    "Bhutan|Bolivia|Bosnia & Herzegovina|Botswana|Brazil|Brunei|Bulgaria|Burkina Faso|Burundi|"
    "Cambodia|Cameroon|Canada|Cape Verde|Central African Republic|Chad|Chile|China|Colombia|"
    "Comoros|Congo - Brazzaville|Congo - Kinshasa|Costa Rica|Côte d’Ivoire|Croatia|Cuba|Cyprus|"
    "Czechia|Denmark|Djibouti|Dominica|Dominican Republic|Ecuador|Egypt|El Salvador|"
    "Equatorial Guinea|Eritrea|Estonia|Eswatini|Ethiopia|Fiji|Finland|France|Gabon|Gambia|"
    "Germany|Ghana|Greece|Grenada|Guatemala|Guinea|Guinea-Bissau|Guyana|Haiti|Honduras|"
    "Hong Kong|Hungary|Iceland|India|Indonesia|Iran|Iraq|Ireland|Israel|Italy|"
    "Jamaica|Japan|Jordan|Kazakhstan|Kenya|Kiribati|Kosovo|Kuwait|Kyrgyzstan|Laos|Latvia|"
    "Lebanon|Lesotho|Liberia|Libya|Liechtenstein|Lithuania|Luxembourg|Macao|Madagascar|"
    "Malawi|Malaysia|Maldives|Mali|Malta|Marshall Islands|Mauritania|Mauritius|Mexico|"
    "Micronesia|Moldova|Monaco|Mongolia|Montenegro|Morocco|Mozambique|Myanmar (Burma)|Namibia|"
    "Nauru|Nepal|Netherlands|New Zealand|Nicaragua|Niger|Nigeria|North Korea|North Macedonia|"
    "Norway|Oman|Pakistan|Palau|Palestine|Panama|Papua New Guinea|Paraguay|Peru|"
    "Philippines|Poland|Portugal|Puerto Rico|Qatar|Romania|Russia|Rwanda|Samoa|San Marino|"
    "São Tomé & Príncipe|Saudi Arabia|Senegal|Serbia|Seychelles|Sierra Leone|Singapore|Slovakia|"
    "Slovenia|Solomon Islands|Somalia|South Africa|South Korea|South Sudan|Spain|Sri Lanka|"
    "St. Kitts & Nevis|St. Lucia|St. Vincent & Grenadines|Sudan|Suriname|Sweden|Switzerland|Syria|"
    "Taiwan|Tajikistan|Tanzania|Thailand|Timor-Leste|Togo|Tonga|Trinidad & Tobago|Tunisia|"
    "Türkiye|Turkmenistan|Tuvalu|Uganda|Ukraine|United Arab Emirates|United Kingdom|United States|"
    "Uruguay|Uzbekistan|Vanuatu|Vatican City|Venezuela|Vietnam|Yemen|Zambia|Zimbabwe"
).split("|")
ALIASES = {
    "usa": "United States",
    "us": "United States",
    "united states of america": "United States",
    "uk": "United Kingdom",
    "great britain": "United Kingdom",
    "uae": "United Arab Emirates",
    "czech republic": "Czechia",
    "turkey": "Türkiye",
    "the netherlands": "Netherlands",
    "holland": "Netherlands",
    "hong kong sar china": "Hong Kong",
    "macao sar china": "Macao",
    "macau": "Macao",
    "palestinian territories": "Palestine",
    "myanmar": "Myanmar (Burma)",
    "ivory coast": "Côte d’Ivoire",
    "polska": "Poland",
    "deutschland": "Germany",
}


def fold(text: str) -> str:
    """Without case, accents and dots: "U.S.A." is "usa", "Türkiye" is "turkiye"."""
    plain = "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))
    return " ".join(plain.casefold().replace(".", "").replace("’", "'").replace("&", "and").split())


BY_NAME = {fold(name): name for name in COUNTRIES} | ALIASES


def split_country(text: str | None) -> tuple[str | None, str | None]:
    """``(city, country)`` of a location that ends with a country: "Warsaw, Poland" ->
    ``("Warsaw", "Poland")``, "Poland" -> ``(None, "Poland")``. Any other text is a city as it stands."""
    city, _, last = (text or "").rpartition(",")
    country = BY_NAME.get(fold(last))
    if country is None:
        return text or None, None
    return city.strip() or None, country
