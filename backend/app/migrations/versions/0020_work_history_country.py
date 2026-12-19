"""Give a career entry a country of its own, read from its location where that ends with one
("Warsaw, Poland" becomes Warsaw, in Poland).

Revision ID: 0020
Revises: 0019
Create Date: 2026-12-19
"""

import unicodedata
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0020"
down_revision: str | Sequence[str] | None = "0019"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# As in app.services.countries when this was written.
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
    """``(city, country)`` of a location."""
    city, _, last = (text or "").rpartition(",")
    country = BY_NAME.get(fold(last))
    if country is None:
        return text or None, None
    return city.strip() or None, country


work_history = sa.table(
    "work_history",
    sa.column("id", sa.Integer),
    sa.column("location", sa.String),
    sa.column("country", sa.String),
)


def upgrade() -> None:
    with op.batch_alter_table("work_history", schema=None) as batch_op:
        batch_op.add_column(sa.Column("country", sa.String(length=128), nullable=True))

    connection = op.get_bind()
    rows = connection.execute(
        sa.select(work_history.c.id, work_history.c.location).where(work_history.c.location.is_not(None))
    ).all()
    for entry_id, location in rows:
        city, country = split_country(location)
        if country:
            connection.execute(
                work_history.update().where(work_history.c.id == entry_id).values(location=city, country=country)
            )


def downgrade() -> None:
    connection = op.get_bind()
    rows = connection.execute(
        sa.select(work_history.c.id, work_history.c.location, work_history.c.country).where(
            work_history.c.country.is_not(None)
        )
    ).all()
    for entry_id, location, country in rows:
        text = ", ".join(filter(None, (location, country)))[:256]
        connection.execute(work_history.update().where(work_history.c.id == entry_id).values(location=text))
    with op.batch_alter_table("work_history", schema=None) as batch_op:
        batch_op.drop_column("country")
