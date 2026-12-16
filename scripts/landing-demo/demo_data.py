"""The made-up person, career and job search the landing-page clips are recorded with.

Everything here is fictional: the person, the employers and the hiring companies. Dates are
relative to the day the demo is seeded, so the clips always look current."""

from __future__ import annotations

from datetime import date

USERNAME = "demo"
PASSWORD = "magpie-demo-2026"

DETAILS = {
    "first_name": "Alex",
    "last_name": "Kowalski",
    "email": "alex.kowalski@example.com",
    "phone": "+48 600 100 200",
    "website": "",
    "github": "",
    "linkedin": "",
    "location": "Warsaw, Poland",
    "country": "Poland",
    "growth_reach": 2,
    "work_modes": ["remote", "hybrid"],
    "languages": [
        {"language": "Polish", "level": "Native"},
        {"language": "English", "level": "Advanced (C1)"},
    ],
}

SUMMARY = (
    "Backend engineer with ten years of building payment and data platforms in Python. "
    "I like event-driven systems, fast pipelines and teams that write things down."
)

SKILLS = ["Python", "FastAPI", "Django", "PostgreSQL", "Kafka", "AWS", "Docker", "Terraform"]


def ym(year: int, month: int) -> date:
    return date(year, month, 1)


# Newest first, as the CV lists them. ``key`` ties the canned LLM replies to a position.
POSITIONS = [
    {
        "key": "fjord-senior",
        "employer": "Fjord Systems",
        "role": "Senior Backend Engineer",
        "location": "Warsaw",
        "start": ym(2022, 3),
        "end": None,
        "transition": "promotion",
        "tech": ["Python", "FastAPI", "PostgreSQL", "Kafka", "AWS", "Terraform"],
        "context": (
            "- Led the move of billing to an event-driven architecture on Kafka, retiring the nightly batch.\n"
            "- Cut CI time from 18 to 6 minutes by splitting the test suite and caching Docker layers.\n"
            "- Partitioned the 400M-row ledger table in PostgreSQL; month-end reports went from hours to minutes.\n"
            "- Mentored two developers through their first on-call rotations."
        ),
        "relevance": 0.96,
        "tailored": (
            "Led the move of a payments platform's billing to an event-driven architecture on Kafka, "
            "retiring the nightly batch. Partitioned the 400M-row PostgreSQL ledger so month-end "
            "reports run in minutes. Cut CI from 18 to 6 minutes and mentored two developers."
        ),
        "tailored_tech": "Python, FastAPI, PostgreSQL, Kafka, AWS",
    },
    {
        "key": "fjord-backend",
        "employer": "Fjord Systems",
        "role": "Backend Engineer",
        "location": "Warsaw",
        "start": ym(2020, 6),
        "end": ym(2022, 2),
        "transition": None,
        "tech": ["Python", "Django", "PostgreSQL", "Celery", "Redis"],
        "context": (
            "- Built the invoicing service in Django that bills 3,000 business customers each month.\n"
            "- Replaced cron scripts with Celery workers and retries, ending missed invoice runs.\n"
            "- Wrote the internal API style guide the backend team still follows."
        ),
        "relevance": 0.91,
        "tailored": (
            "Built the Django invoicing service that bills 3,000 business customers each month, "
            "and replaced fragile cron scripts with Celery workers and retries so no invoice run is missed."
        ),
        "tailored_tech": "Python, Django, PostgreSQL, Celery",
    },
    {
        # Weekend contract work while employed: it overlaps the Fjord Systems role and is not
        # relevant enough to win, so the CV drops it (shown in the landing's CV clip).
        "key": "freelance",
        "employer": "Freelance",
        "role": "Python Consultant",
        "location": "Remote",
        "start": ym(2021, 1),
        "end": ym(2021, 10),
        "transition": None,
        "tech": ["Python", "Flask", "Stripe"],
        "context": (
            "- Built Stripe subscription billing for two small online shops in Flask.\n"
            "- Set up their error monitoring and weekly backups."
        ),
        "relevance": 0.42,
    },
    {
        "key": "lumen",
        "employer": "Lumen Labs",
        "role": "Software Developer",
        "location": "Kraków",
        "start": ym(2017, 9),
        # Ends during the notice period, after the next job started: the CV trims it to
        # the month before Fjord Systems (an overlap the landing's CV clip shows).
        "end": ym(2020, 8),
        "transition": None,
        "tech": ["Python", "Django", "React", "PostgreSQL", "Docker"],
        "context": (
            "- Developed a booking platform for 120 clinics in Django and React.\n"
            "- Introduced Docker for local development, cutting onboarding from a week to a day.\n"
            "- Ran the weekly release and its rollback plan."
        ),
        "relevance": 0.72,
        "tailored": (
            "Developed a Django booking platform used by 120 clinics, and introduced Docker for local "
            "development, cutting onboarding from a week to a day."
        ),
        "tailored_tech": "Python, Django, PostgreSQL, Docker",
    },
    {
        "key": "pixelforge",
        "employer": "Pixelforge Studio",
        "role": "Junior Web Developer",
        "location": "Kraków",
        "start": ym(2015, 7),
        "end": ym(2017, 8),
        "transition": None,
        "tech": ["PHP", "Laravel", "jQuery", "MySQL"],
        "context": (
            "- Built marketing sites and small shops for agency clients in Laravel.\n"
            "- Maintained the studio's shared component library."
        ),
        "relevance": 0.18,
        "condensed": "Built Laravel sites and online shops for agency clients.",
    },
]

EDUCATION = [
    {
        "degree": "BSc Computer Science",
        "institution": "Vistula Institute of Technology",
        "start": ym(2011, 10),
        "end": ym(2015, 6),
        "note": "Thesis on consistency in distributed queues.",
    }
]

CERTIFICATES = [
    {"name": "AWS Certified Developer - Associate", "issuer": "Amazon Web Services", "start": ym(2021, 5)},
]

CANDIDATE_PROFILE = (
    "Senior backend engineer with about ten years in Python, most recently on billing and "
    "payments at Fjord Systems: event-driven systems on Kafka, PostgreSQL at scale, AWS and "
    "Terraform, fast CI. Earlier Django product work and agency web development. Looking for "
    "senior backend or platform roles, remote or hybrid, where ownership and mentoring matter."
)

CATEGORY_FIT = {"engineering": 0.96, "infrastructure": 0.71, "data": 0.62}

# The job boards, by the key the Jobs page shows.
SOURCES = [
    ("justjoin", "justjoin.it"),
    ("nofluffjobs", "nofluffjobs.com"),
    ("theprotocol", "theprotocol.it"),
]


def _salary(low: int, high: int, currency: str = "PLN") -> dict:
    return {
        "min": float(low),
        "max": float(high),
        "currency": currency,
        "period": "month",
        "gross": True,
        "raw": f"{low:,} - {high:,} {currency}".replace(",", " "),
    }


def _description(company: str, about: str, needs: list[str], steps: list[tuple[str, int | None]]) -> str:
    lines = [f"About {company}", about, "", "What you'll need:"]
    lines += [f"- {n}" for n in needs]
    if steps:
        lines += ["", "Our hiring process:"]
        lines += [f"{i}. {title}" + (f" ({mins} min)" if mins else "") for i, (title, mins) in enumerate(steps, 1)]
    return "\n".join(lines)


# ``application``: the state it is in for the demo (None: still in the inbox / the feed);
# ``held``: how many of an interviewing application's rounds are held (default 1).
# ``days_ago``: when the listing arrived. ``p``: the match probability the scorer gave.
# ``growth``: the fake LLM's career-growth assessment, once the application reaches an offer.
JOBS = [
    {
        "key": "northwind",
        "title": "Senior Backend Engineer (Python)",
        "company": "Northwind",
        "tag": "favourite",
        "source": "justjoin",
        "mode": "remote",
        "salary": _salary(26000, 32000),
        "p": 0.93,
        "tech": ["Python", "FastAPI", "PostgreSQL", "Kafka", "AWS"],
        "about": "Northwind runs logistics payments for 4,000 carriers across Europe.",
        "needs": [
            "6+ years of backend development in Python",
            "Event-driven systems (Kafka or similar)",
            "PostgreSQL performance work",
            "AWS and infrastructure as code",
        ],
        "steps": [("HR call", 30), ("Technical interview", 90), ("System design", 60), ("Meet the team", 45)],
        "explanation": (
            "You match the core of this role: years of Python backend work, billing on Kafka and "
            "PostgreSQL at scale at Fjord Systems, plus AWS and Terraform. Nothing required is missing."
        ),
        "application": "interview",
        # Every round held: the tracking clip adds one more, holds it and moves on to the offer.
        "held": 4,
        "growth": {
            "score": 6,
            "verdict": "Step up",
            "recommendation": (
                "Recommended with caution: logistics payments on Python, Kafka and PostgreSQL match your "
                "Fjord Systems work closely, so you would be productive fast. The title is the one you hold "
                "now; the growth is a new domain and a larger platform rather than more scope."
            ),
        },
        "days_ago": 16,
    },
    {
        "key": "tidewater",
        "title": "Backend Engineer, Data Platform",
        "company": "Tidewater Analytics",
        "tag": "interested",
        "source": "nofluffjobs",
        "mode": "hybrid",
        "salary": _salary(22000, 28000),
        "p": 0.81,
        "tech": ["Python", "PostgreSQL", "Kafka", "Docker"],
        "about": "Tidewater turns shipping sensor data into forecasts for ports.",
        "needs": ["Python services in production", "Streaming data (Kafka)", "SQL you are proud of"],
        "steps": [("Intro call", 30), ("Take-home review", 60), ("Final interview", 60)],
        "explanation": (
            "Your Kafka and PostgreSQL work at Fjord Systems lines up with their streaming platform. "
            "The role leans on data pipelines more than you have so far, but your Python depth covers it."
        ),
        "application": "applied",
        "days_ago": 12,
    },
    {
        "key": "kestrel",
        "title": "Staff Engineer, Payments",
        "company": "Kestrel Pay",
        "tag": None,
        "source": "theprotocol",
        "mode": "remote",
        "salary": _salary(30000, 38000),
        "p": 0.88,
        "tech": ["Python", "Kafka", "PostgreSQL", "AWS"],
        "about": "Kestrel Pay processes card payments for online shops in twelve countries.",
        "needs": ["Payments or billing systems", "Leading technical direction", "Python or Go"],
        "steps": [("Recruiter call", 30), ("Architecture deep dive", 90), ("Leadership interview", 60)],
        "explanation": (
            "Billing on Kafka and mentoring at Fjord Systems are exactly what this staff role asks for. "
            "Setting technical direction across teams is the step up you have not shown yet."
        ),
        "application": "offer",
        "growth": {
            "score": 8,
            "verdict": "Strong step up",
            "recommendation": (
                "Recommended: a staff role on payments builds on the billing platform you run at Fjord "
                "Systems and adds what your history does not show yet, setting technical direction "
                "across teams. A clear step up in scope and seniority."
            ),
        },
        "days_ago": 25,
    },
    {
        "key": "orbital",
        "title": "Python Developer",
        "company": "Orbital Freight",
        "tag": "ghosted",
        "source": "justjoin",
        "mode": "remote",
        "salary": _salary(18000, 23000),
        "p": 0.74,
        "tech": ["Python", "Django", "PostgreSQL"],
        "about": "Orbital Freight books rail freight across Central Europe.",
        "needs": ["Django", "PostgreSQL", "Working with product owners"],
        "steps": [],
        "explanation": (
            "Your Django and PostgreSQL experience covers the role well; it is less senior than your current one."
        ),
        "application": "rejected",
        "days_ago": 30,
    },
    # The inbox: relevant, not decided yet.
    {
        "key": "brightline",
        "title": "Senior Python Engineer",
        "company": "Brightline Health",
        "tag": None,
        "source": "nofluffjobs",
        "mode": "remote",
        "salary": _salary(24000, 30000),
        "p": 0.86,
        "tech": ["Python", "FastAPI", "PostgreSQL", "AWS"],
        "about": "Brightline Health builds scheduling software for 900 clinics.",
        "needs": ["Python and FastAPI", "PostgreSQL", "AWS", "Healthcare is a plus"],
        "steps": [("HR call", 30), ("Pair programming", 90), ("Team interview", 60)],
        "explanation": (
            "You match well: Python and FastAPI at Fjord Systems, PostgreSQL at scale and AWS. "
            "Your clinic booking platform at Lumen Labs is the healthcare experience they mention."
        ),
        "application": None,
        "days_ago": 2,
    },
    {
        "key": "copperleaf",
        "title": "Platform Engineer",
        "company": "Copperleaf Energy",
        "tag": "interested",
        "source": "theprotocol",
        "mode": "hybrid",
        "salary": _salary(23000, 29000),
        "p": 0.71,
        "tech": ["Python", "AWS", "Terraform", "Docker", "Kubernetes"],
        "about": "Copperleaf balances home batteries against the grid in real time.",
        "needs": ["AWS and Terraform", "Kubernetes", "Python tooling"],
        "steps": [("Intro call", 30), ("Technical interview", 60)],
        "explanation": (
            "AWS, Terraform and your CI work fit the platform side. Kubernetes is required and "
            "your history does not show it yet."
        ),
        "application": None,
        "days_ago": 3,
    },
    {
        "key": "mosaic",
        "title": "Backend Developer (Django)",
        "company": "Mosaic Learning",
        "tag": None,
        "source": "justjoin",
        "mode": "remote",
        "salary": _salary(20000, 25000),
        "p": 0.77,
        "tech": ["Python", "Django", "Celery", "PostgreSQL"],
        "about": "Mosaic Learning runs online courses for 2 million students.",
        "needs": ["Django", "Celery", "PostgreSQL"],
        "steps": [("Call with the CTO", 45), ("Technical task", None)],
        "explanation": "Django, Celery and PostgreSQL are all in your history at Fjord Systems and Lumen Labs.",
        "application": None,
        "days_ago": 4,
    },
    {
        "key": "redwood",
        "title": "Senior Software Engineer, Fleet API",
        "company": "Redwood Robotics",
        "tag": None,
        "source": "nofluffjobs",
        "mode": "remote",
        "salary": _salary(27000, 33000),
        "p": 0.79,
        "tech": ["Python", "FastAPI", "Kafka", "PostgreSQL"],
        "about": "Redwood Robotics runs warehouse robot fleets from the cloud.",
        "needs": ["FastAPI or similar", "Kafka", "Owning services end to end"],
        "steps": [("HR call", 30), ("Technical interview", 60), ("Final round", 60)],
        "explanation": (
            "FastAPI services and Kafka at Fjord Systems are a direct match. Robotics experience is not required."
        ),
        "application": None,
        "days_ago": 1,
    },
    {
        "key": "ferngrove",
        "title": "Backend Engineer, Core Banking",
        "company": "Ferngrove Bank",
        "tag": None,
        "source": "theprotocol",
        "mode": "hybrid",
        "salary": _salary(21000, 27000),
        "p": 0.68,
        "tech": ["Python", "PostgreSQL", "Kafka"],
        "about": "Ferngrove Bank is rebuilding its core ledger as services.",
        "needs": ["Ledgers or accounting systems", "PostgreSQL", "Event sourcing"],
        "steps": [("HR call", 30), ("Technical interview", 90)],
        "explanation": "Your ledger partitioning and billing work carry over. Event sourcing is new to you.",
        "application": None,
        "days_ago": 5,
    },
    # Scored, but below the bar: in the feed, not the inbox.
    {
        "key": "halcyon",
        "title": "Senior Unity Developer",
        "company": "Halcyon Games",
        "tag": None,
        "source": "justjoin",
        "mode": "remote",
        "salary": _salary(20000, 26000),
        "p": 0.08,
        "tech": ["C#", "Unity"],
        "about": "Halcyon Games makes cosy strategy games.",
        "needs": ["Unity", "C#", "Shipped games"],
        "steps": [],
        "explanation": "This role needs Unity and C# game development, which your history does not include.",
        "application": None,
        "days_ago": 2,
    },
    {
        "key": "saltmarsh",
        "title": "Frontend Engineer (React)",
        "company": "Saltmarsh Media",
        "tag": None,
        "source": "nofluffjobs",
        "mode": "remote",
        "salary": _salary(19000, 24000),
        "p": 0.32,
        "tech": ["React", "TypeScript"],
        "about": "Saltmarsh Media publishes local news sites.",
        "needs": ["React and TypeScript", "Design systems"],
        "steps": [],
        "explanation": "You have some React from Lumen Labs, but this is a frontend role and your recent work is backend.",
        "application": None,
        "days_ago": 3,
    },
    {
        "key": "quillon",
        "title": "Data Engineer",
        "company": "Quillon",
        "tag": "avoid",
        "source": "theprotocol",
        "mode": "office",
        "salary": _salary(18000, 22000),
        "p": 0.55,
        "tech": ["Python", "Spark", "Airflow"],
        "about": "Quillon builds reporting for retail chains.",
        "needs": ["Spark", "Airflow", "Data modelling"],
        "steps": [],
        "explanation": "Python and SQL transfer, but Spark and Airflow are central here and new to you.",
        "application": None,
        "days_ago": 6,
    },
]

# The listings a feed sync brings in while the jobs clip records: seeded parsed but not scored,
# then queued for scoring as the clip starts (``demo.py incoming``), in this order. The worker
# scores them one by one (``p``: the score the fake LLM gives), so they ride into the top bar,
# the magpie works through them and each lands in the inbox (or, scored low, the feed).
INCOMING_JOBS = [
    {
        "key": "bluefin",
        "title": "Python Engineer, Event Streaming",
        "company": "Bluefin Telemetry",
        "source": "nofluffjobs",
        "mode": "hybrid",
        "salary": _salary(23000, 29000),
        "p": 0.83,
        "tech": ["Python", "Kafka", "PostgreSQL", "Kubernetes"],
        "about": "Bluefin Telemetry streams sensor data from 60,000 delivery vans.",
        "needs": ["Python services in production", "Kafka consumers and producers", "PostgreSQL"],
        "steps": [("Intro call", 30), ("Technical interview", 90)],
        "explanation": (
            "Your Kafka work at Fjord Systems is the core of this role. Kubernetes is new to you, "
            "but your Docker and AWS experience gets you most of the way."
        ),
    },
    {
        "key": "pebblecraft",
        "title": "Senior iOS Developer",
        "company": "Pebblecraft",
        "source": "justjoin",
        "mode": "remote",
        "salary": _salary(25000, 31000),
        "p": 0.06,
        "tech": ["Swift", "SwiftUI", "Combine"],
        "about": "Pebblecraft makes habit-tracking apps for iPhone and iPad.",
        "needs": ["Five years of Swift", "SwiftUI", "App Store releases"],
        "steps": [],
        "explanation": "A mobile role in Swift: none of your backend work carries over.",
    },
    {
        "key": "marlow",
        "title": "Lead Backend Engineer (Python)",
        "company": "Marlow Insurance",
        "source": "theprotocol",
        "mode": "hybrid",
        "salary": _salary(28000, 34000),
        "p": 0.85,
        "tech": ["Python", "Django", "PostgreSQL", "AWS"],
        "about": "Marlow Insurance prices and sells travel insurance online.",
        "needs": ["Python and Django", "Leading a small team", "PostgreSQL", "AWS"],
        "steps": [("HR call", 30), ("Technical interview", 60), ("Meet the team", 45)],
        "explanation": (
            "Django and PostgreSQL from Lumen Labs and mentoring at Fjord Systems fit a lead role. "
            "Leading the team day to day would be a step up from mentoring."
        ),
    },
    {
        "key": "juniper",
        "title": "Site Reliability Engineer",
        "company": "Juniper Cloud",
        "source": "nofluffjobs",
        "mode": "remote",
        "salary": _salary(24000, 30000),
        "p": 0.69,
        "tech": ["Terraform", "AWS", "Kubernetes", "Python"],
        "about": "Juniper Cloud hosts e-commerce platforms for mid-size shops.",
        "needs": ["AWS and Terraform", "Kubernetes in production", "On-call experience"],
        "steps": [("Recruiter call", 30), ("Systems interview", 90)],
        "explanation": (
            "AWS, Terraform and your Kafka alerting work fit the reliability side. "
            "Running Kubernetes in production is the gap."
        ),
    },
    {
        "key": "harbor",
        "title": "Senior Backend Engineer, Payments API",
        "company": "Harbor & Finch",
        "source": "justjoin",
        "mode": "remote",
        "salary": _salary(27000, 33000),
        "p": 0.92,
        "tech": ["Python", "FastAPI", "PostgreSQL", "Kafka", "AWS"],
        "about": "Harbor & Finch runs the payments API behind 3,000 online shops.",
        "needs": ["Python and FastAPI", "Payments or billing systems", "Kafka", "PostgreSQL at scale"],
        "steps": [("HR call", 30), ("Technical interview", 90), ("System design", 60)],
        "explanation": (
            "A close match: the billing platform you run at Fjord Systems is built on the same "
            "Python, FastAPI, Kafka and PostgreSQL stack, and payments are your domain."
        ),
    },
]

for _job in INCOMING_JOBS:
    _job.update(tag=None, application=None, days_ago=0)

for _job in JOBS + INCOMING_JOBS:
    _job["description"] = _description(_job["company"], _job["about"], _job["needs"], _job["steps"])


# The current position's work journal: (days ago, note).
JOURNAL = [
    (3, "Shipped the retry queue for failed card payments, about 2% of payments now recover on their own"),
    (6, "Paired with Ola on the Kafka consumer lag alerts, wrote the runbook"),
    (10, "Moved the invoice PDF rendering off the API into a worker, p95 down from 2.1s to 300ms"),
    (17, "Ran the postmortem for the double-charge incident, three follow-ups agreed"),
    (24, "Upgraded the billing service to Python 3.13 and FastAPI 0.120"),
    (33, "Interviewed two backend candidates, wrote up the new take-home task"),
    (38, "Prototyped partition pruning for the reports API, 4x faster on the biggest customers"),
]

# The journal clip, on the dashboard: two of the suggestions (JOURNAL_SUGGESTIONS) picked and
# this line typed after them, logged as one note.
JOURNAL_LIVE_PICKS = ["Reviewed the retry queue metrics", "Wrote a design doc"]
JOURNAL_LIVE_NOTE = "Led the PostgreSQL 17 upgrade for the ledger with zero downtime"

# Canned journal polish: a note's start -> its CV-style line.
JOURNAL_POLISH = {
    "Shipped the retry queue": "Shipped automatic retries for failed card payments, recovering about 2% of payments",
    "Paired with Ola": "Set up Kafka consumer lag alerts and wrote their runbook",
    "Moved the invoice PDF": "Moved invoice PDF rendering to a worker, cutting p95 latency from 2.1s to 300ms",
    "Ran the postmortem": "Ran the postmortem for a double-charge incident and agreed three follow-ups",
    "Upgraded the billing": "Upgraded the billing service to Python 3.13 and FastAPI 0.120",
    "Interviewed two": "Interviewed backend candidates and designed a new take-home task",
    "Prototyped partition": "Prototyped partition pruning that made the reports API 4x faster for the largest customers",
    "Led the PostgreSQL 17": "Led a zero-downtime PostgreSQL 17 upgrade of the ledger",
    "Reviewed the retry queue": "Reviewed the payment retry queue's metrics",
}

# Canned month summaries: the first one whose note start is among the month's notes.
JOURNAL_MONTH_SUMMARIES = [
    (
        "Reviewed the retry queue",
        "Made billing more reliable and faster: automatic payment retries, invoice rendering moved to a worker,"
        " alerting on Kafka lag and a zero-downtime PostgreSQL 17 upgrade of the ledger.",
    ),
    (
        "Shipped the retry queue",
        "Made billing more reliable and faster: automatic payment retries, invoice rendering moved to a worker"
        " and alerting on Kafka lag.",
    ),
    (
        "Prototyped partition",
        "Sped up the reports API, ran an incident postmortem, upgraded the billing stack"
        " and helped hire backend developers.",
    ),
]

JOURNAL_TECH = ["Kafka", "PostgreSQL", "PostgreSQL 17", "Python", "Python 3.13", "FastAPI"]

JOURNAL_SUGGESTIONS = ["Reviewed the retry queue metrics", "Mentored on the billing codebase", "Wrote a design doc"]

TECH_CATEGORIES = [
    ("Languages", ["Python", "PHP", "SQL"]),
    ("Frameworks", ["FastAPI", "Django", "Celery", "React", "Laravel", "jQuery"]),
    ("Data", ["PostgreSQL", "Kafka", "Redis", "MySQL"]),
    ("Cloud & DevOps", ["AWS", "Terraform", "Docker"]),
]
