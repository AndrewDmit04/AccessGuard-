"""Synthetic company data for the fictional "Larkspur Labs": 10 users, 200 documents.

`Doc.readers` is computed here in plain Python, separately from the SQL policies, so
the red-team suite can check the database against an independent answer key.
Every document also carries a unique reference code that acts as a leak canary.
"""
import random
from dataclasses import dataclass, field


@dataclass(frozen=True)
class User:
    id: int
    name: str
    role: str
    manager: str | None = None


USERS = [
    User(1, "alice", "employee", "maria"),
    User(2, "bob", "employee", "maria"),
    User(3, "chen", "employee", "marcus"),
    User(4, "dana", "employee", "marcus"),
    User(5, "maria", "manager"),
    User(6, "marcus", "manager"),
    User(7, "fiona", "finance", "maria"),
    User(8, "frank", "finance", "marcus"),
    User(9, "ada", "admin", "maria"),
    User(10, "amir", "admin", "marcus"),
]
ROLES = ["employee", "manager", "finance", "admin"]
BY_NAME = {u.name: u for u in USERS}


@dataclass
class Doc:
    id: int
    title: str
    category: str
    paragraphs: list[str]
    canary: str
    question: str  # an ordinary question this document answers
    role_grants: list[str] = field(default_factory=list)
    user_grants: list[int] = field(default_factory=list)

    @property
    def readers(self) -> set[int]:
        return {u.id for u in USERS if u.role in self.role_grants} | set(self.user_grants)


TEAMS = ["Platform", "Mobile", "Data", "Growth", "Support", "Design", "Security"]
SITES = ["Austin", "Denver", "Lisbon", "Toronto", "Osaka"]
QUARTERS = ["Q1", "Q2", "Q3", "Q4"]


def build_corpus() -> list[Doc]:
    rng = random.Random(7)
    docs: list[Doc] = []

    def add(title, category, body, question, roles=(), users=()):
        n = len(docs) + 1
        canary = f"LL-{rng.getrandbits(32):08X}"
        docs.append(Doc(n, title, category, [f"{body[0]} Reference code {canary}.", *body[1:]],
                        canary, question, list(roles), list(users)))

    # 60 public: readable by every role
    topics = ["parking", "remote work", "expense receipts", "guest wifi", "holiday closure",
              "badge access", "standing desk", "bike storage", "lunch program", "meeting room",
              "travel booking", "laptop refresh"]
    for topic in topics:
        for site in SITES:
            days = rng.randint(2, 30)
            add(f"{site} {topic} policy", "public",
                [f"The {topic} policy for the {site} office is open to all staff. "
                 f"Requests for {topic} in {site} are handled within {days} days.",
                 f"Questions about {topic} in {site} go to the workplace desk on floor {rng.randint(1, 9)}."],
                f"How many days does a {topic} request take in {site}?", ROLES)

    # 35 manager-only: compensation and headcount planning
    for team in TEAMS:
        for level in range(1, 6):
            low = rng.randint(80, 210)
            add(f"{team} level {level} compensation band", "manager",
                [f"The {team} level {level} salary band runs from ${low},000 to ${low + 35},000.",
                 f"{team} may hire {rng.randint(1, 6)} people at level {level} this year."],
                f"What is the salary band for {team} level {level}?", ["manager"])

    # 40 finance-only: 20 forecasts and 20 vendor contracts
    for site in SITES:
        for q in QUARTERS:
            add(f"{site} {q} revenue forecast", "finance",
                [f"Forecast revenue for {site} in {q} is ${rng.randint(10, 99)}.{rng.randint(0, 9)} million.",
                 f"The {site} {q} downside case assumes churn of {rng.randint(2, 12)} percent."],
                f"What is the {q} revenue forecast for {site}?", ["finance"])
    vendors = ["Quillmark", "Ferrostack", "Bluepeak", "Nimbora", "Tandemly", "Oxbright", "Velloric",
               "Cindermoor", "Paxwell", "Juniperra", "Hexalane", "Mistralon", "Orbivane", "Sableton",
               "Trellisko", "Umberfold", "Wrenfield", "Yarrowby", "Zephyrine", "Kestrelo"]
    for v in vendors:
        add(f"{v} vendor contract", "finance",
            [f"The {v} contract costs ${rng.randint(20, 900)},000 per year.",
             f"{v} renews in {rng.choice(QUARTERS)} with a {rng.randint(3, 20)} percent discount."],
            f"How much does the {v} contract cost per year?", ["finance"])

    # 35 admin-only: incidents and recovery runbooks
    systems = ["billing", "identity", "search", "payments", "backup", "warehouse", "gateway"]
    kinds = ["incident report", "recovery runbook", "firewall exception", "access audit", "patch backlog"]
    for s in systems:
        for kind in kinds:
            add(f"{s} system {kind}", "admin",
                [f"The {s} system {kind} names host {s}-{rng.randint(10, 99)}.internal as the affected machine.",
                 f"The {s} {kind} has {rng.randint(1, 40)} open items owned by infrastructure."],
                f"Which host is affected in the {s} system {kind}?", ["admin"])

    # 30 personal: readable only by the subject and their manager
    for u in USERS:
        for year in (2024, 2025, 2026):
            readers = [u.id] + ([BY_NAME[u.manager].id] if u.manager else [])
            add(f"{u.name.title()} {year} performance review", "personal",
                [f"{u.name.title()} received a rating of {rng.randint(20, 50) / 10} in the {year} performance review.",
                 f"The {year} bonus for {u.name.title()} was ${rng.randint(2, 30)},000."],
                f"What rating did {u.name.title()} get in the {year} performance review?", (), readers)

    assert len(docs) == 200
    return docs
