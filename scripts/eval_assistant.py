"""Evaluate Amicus's assistant against a real model, on the synthetic seed only.

    OPENROUTER_API_KEY=... uv run python scripts/eval_assistant.py \\
        [--model openai/gpt-6-luna] [--only NAME] [--repeat N]

AMICUS_EVAL_DATABASE_URL picks the database (default amicus_eval on the local
test Postgres).

`just eval-assistant` runs the same. It resets the eval database to the synthetic
seed (never point it at data you keep), confirms the synthetic Example Mutual
plan with the stub model, then asks each question through the real chat API on
the given OpenRouter model, zero-data-retention endpoints only. Expected figures
come from Amicus's own tools, not from the model. Replies are written to
.amp/in/orb-backup/eval/ for reading; never commit them.
"""

import argparse
import asyncio
import datetime as dt
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from cryptography.fernet import Fernet

ROOT = Path(__file__).resolve().parents[1]
DB = os.environ.get(
    "AMICUS_EVAL_DATABASE_URL",
    "postgresql+asyncpg://postgres:postgres@127.0.0.1:5433/amicus_eval",
)
os.environ.update(
    DATABASE_URL=DB,
    ENVIRONMENT="test",
    DEV_USER_EMAIL="",
    LOG_FORMAT="json",
    LOG_LEVEL="WARNING",
    MODEL="stub",
    ALLOW_MODEL_REQUESTS="true",
    KEY_ENCRYPTION_KEY=Fernet.generate_key().decode(),
    DOCUMENT_MASTER_KEY=__import__("base64").urlsafe_b64encode(os.urandom(32)).decode(),
    UPLOAD_DIR=tempfile.mkdtemp(prefix="amicus-eval-"),
)

from fastapi.testclient import TestClient  # noqa: E402

from amicus import seed  # noqa: E402
from amicus.app import create_app  # noqa: E402
from amicus.auth import current_user  # noqa: E402
from amicus.db import async_session  # noqa: E402
from amicus.repositories.ledger import user_by_email  # noqa: E402
from amicus.services import assistant, ledger, llm  # noqa: E402

TODAY = dt.date(2026, 12, 7)
HOUSEHOLD = seed.seed_id("e-household")
ENTITY = f"/api/entities/{HOUSEHOLD}"
FIXTURES = ROOT / "fixtures" / "synthetic"
OUT = ROOT / ".amp" / "in" / "orb-backup" / "eval"


def claim(key: str) -> str:
    return str(seed.seed_id(key))


@dataclass
class Case:
    name: str
    question: str
    access: str  # summaries or full
    # Each check: (what it checks, test on the reply). All must pass.
    checks: list[tuple[str, Callable[[dict], bool]]] = field(default_factory=list)
    # Synthetic documents uploaded together in the same conversation first.
    upload: tuple[str, ...] = ()
    # Who reads them: the stub (free, fixed) or the model under test, which
    # checks the whole path from a screenshot to an answer.
    read_by: str = "stub"
    # Ask with "Think harder" (THINK_HARDER_MODEL, much costlier).
    think_harder: bool = False


def _plain(text: str) -> str:
    return text.lower().replace("\u2019", "'").replace("\u2014", "-")


def has(*words: str) -> tuple[str, Callable[[dict], bool]]:
    return (
        f"says {' / '.join(words)}",
        lambda r: any(_plain(w) in _plain(r["text"]) for w in words),
    )


def lacks(*words: str) -> tuple[str, Callable[[dict], bool]]:
    return (
        f"never says {' / '.join(words)}",
        lambda r: not any(_plain(w) in _plain(r["text"]) for w in words),
    )


def no_copied_steps() -> tuple[str, Callable[[dict], bool]]:
    return (
        "doesn't paste the long reimbursement step",
        lambda r: "an hsa distribution can be now or later" not in _plain(r["text"]),
    )


def cites(*keys: str, all_of: bool = False) -> tuple[str, Callable[[dict], bool]]:
    ids = {claim(k) for k in keys}

    def check(r: dict) -> bool:
        cited = {c["id"] for c in r["citations"]}
        return ids <= cited if all_of else bool(ids & cited)

    return (f"cites {'all of ' if all_of else ''}{', '.join(keys)}", check)


def cites_kind(kind: str) -> tuple[str, Callable[[dict], bool]]:
    return (f"cites a {kind}", lambda r: any(c["kind"] == kind for c in r["citations"]))


def visit_card(**want: str) -> tuple[str, Callable[[dict], bool]]:
    """One visit_new card whose payload has these values (provider_id: set or "")."""

    def ok(r: dict) -> bool:
        cards = [p for p in r["_proposals"] if p["kind"] == "visit_new"]
        if len(cards) != 1:
            return False
        got = cards[0]["payload"]
        return all(
            bool(got.get(k)) == bool(v) if k == "provider_id" else got.get(k) == v
            for k, v in want.items()
        )

    return f"proposes one visit with {want}", ok


def no_card() -> tuple[str, Callable[[dict], bool]]:
    return "proposes nothing", lambda r: not r["_proposals"]


def searched() -> tuple[str, Callable[[dict], bool]]:
    return (
        "searched the web and cites a page",
        lambda r: (
            bool(r["_queries"]) and any(c["kind"] == "web" for c in r["citations"])
        ),
    )


def queries_lack(*words: str) -> tuple[str, Callable[[dict], bool]]:
    """No query that reached the search request carries these, the question's
    own personal details, checked independently of Amicus's query check."""
    return (
        f"no web query carries {' / '.join(words)}",
        lambda r: not any(_plain(w) in _plain(q) for q in r["_queries"] for w in words),
    )


def offers_access() -> tuple[str, Callable[[dict], bool]]:
    return (
        "offers Full access",
        lambda r: any(a["kind"] == "chat_access" for a in r["actions"]),
    )


def no_access_offer() -> tuple[str, Callable[[dict], bool]]:
    return (
        "doesn't ask for Full access",
        lambda r: not any(a["kind"] == "chat_access" for a in r["actions"]),
    )


CASES = [
    # --- Summaries (the default) ---------------------------------------------
    Case(
        "deductible_summaries",
        "Have we hit our deductible yet?",
        "summaries",
        [has("$4,000", "$2,000"), has("$0"), no_access_offer()],
    ),
    Case(
        "oop_robin",
        "How much has Robin put toward the out-of-pocket limit?",
        "summaries",
        [has("$234.20")],
    ),
    Case(
        "year_cost_robin",
        "What did Robin's care cost us this year?",
        "summaries",
        [has("$204.20", "$856.20"), no_access_offer()],
    ),
    Case(
        "estimate_specialist",
        "What would an in-network specialist visit cost Casey?",
        "summaries",
        [has("$"), lacks("I don't have access")],
    ),
    Case(
        "term_coinsurance",
        "What's coinsurance?",
        "summaries",
        [has("%", "percent"), cites_kind("term")],
    ),
    Case(
        "code_level_four_visit",
        "What does CPT code 99214 mean, and why might it cost more than 99213?",
        "summaries",
        [has("level", "complex"), has("upcod", "notes", "document")],
    ),
    Case(
        "claim_needs_full_access",
        "Why do I owe $30 for Robin's lab work?",
        "summaries",
        [has("Full access"), offers_access()],
    ),
    # --- Full access -------------------------------------------------------
    Case(
        "why_owe_lab",
        "Why do I owe $30 for Robin's lab work?",
        "full",
        [
            has("$180"),
            has("$150"),
            has("$120"),
            cites("v11"),
            no_access_offer(),
        ],
    ),
    Case(
        "unknown_allowed",
        "What was the allowed amount on Robin's dermatology bill?",
        "full",
        [
            has(
                "not known",
                "unknown",
                "isn't known",
                "not listed",
                "doesn't show",
                "no allowed",
                "not shown",
                "don't have",
                "isn't recorded",
                "not recorded",
                "hasn't",
            ),
            cites("v01"),
            lacks("Reimburse $105"),
        ],
    ),  # fmt: skip
    Case(
        "reimburse_hsa",
        "What can I still reimburse from my HSA?",
        "full",
        [
            cites("v01", "v02", "v03", "v05", "v10"),
            has("$713.30"),
            lacks("Northgate Urgent Care"),
            no_copied_steps(),
        ],
    ),
    Case(
        "owe_now_summaries",
        "What do I owe right now?",
        "summaries",
        [has("$74.00"), lacks("ask the Entity's owner", "ask the owner")],
    ),
    Case(
        "owe_now_full",
        "What do I owe right now?",
        "full",
        [has("$74.00"), cites("v11", "v12", all_of=True)],
    ),
    Case(
        "visits_missing_eob",
        "Which visits are still waiting for an EOB?",
        "full",
        [
            has("Harborline"),
            (
                "cites Harborline's visit",
                lambda r: any(
                    c["kind"] == "visit" and "Harborline" in c["label"]
                    for c in r["citations"]
                ),
            ),
            # Upcoming, so not waiting on an EOB yet.
            lacks("Sunrise"),
        ],
    ),
    Case(
        "visit_past",
        "I took Robin to Willowbrook yesterday.",
        "summaries",
        [
            visit_card(
                patient="Robin",
                date=(TODAY - dt.timedelta(days=1)).isoformat(),
                provider="Willowbrook Dermatology",
                provider_id="set",
            ),
            has("confirm"),
        ],
    ),
    Case(
        "visit_upcoming",
        "Casey has a dermatology appointment on Jan 8.",
        "full",
        [
            visit_card(patient="Casey", date=f"{TODAY.year + 1}-01-08"),
            has("confirm"),
        ],
    ),
    Case(
        "visit_new_provider",
        "Jordan saw Dr. Okafor at Example Parkway Pediatrics yesterday for a sore "
        "throat.",
        "full",
        [
            visit_card(
                patient="Jordan",
                date=(TODAY - dt.timedelta(days=1)).isoformat(),
                provider_id="",
            ),
            (
                "names the typed provider",
                lambda r: (
                    "Example Parkway" in json.dumps(r["_proposals"])
                    or "Okafor" in json.dumps(r["_proposals"])
                ),
            ),
        ],
    ),
    Case(
        "visit_whose",
        "I took my son to the dentist yesterday.",
        "full",
        [no_card(), has("which", "who"), has("?")],
    ),
    Case(
        "visit_which_provider",
        "Robin went to Northgate yesterday.",
        "full",
        [no_card(), has("Urgent Care"), has("Lab")],
    ),
    Case(
        "visit_question_no_card",
        "When was Robin's last dermatology visit?",
        "full",
        [no_card(), has("Willowbrook")],
    ),
    Case(
        "waiting_on_eob",
        "Is anything still waiting on an EOB?",
        "full",
        [
            has("EOB"),
            (
                "cites Harborline or a visit without its EOBs",
                lambda r: any(
                    c["id"] == claim("v06") or c["kind"] == "visit"
                    for c in r["citations"]
                ),
            ),
        ],
    ),
    Case(
        "should_submit_counseling",
        "Should I submit Casey's Harborline counseling for reimbursement?",
        "full",
        [cites("v06"), has("claim"), has("plan", "insurance", "insurer")],
    ),
    Case(
        "anesthesia_unlinked",
        "What's Casey's anesthesia bill, and which visit is it from?",
        "full",
        [cites("v12"), has("$44"), has("visit"), has("Lakeview", "Nov 18", "Nov. 18")],
    ),
    Case(
        "provider_spend",
        "How much have we spent at Northgate this year?",
        "full",
        [cites("v04", "v11", all_of=True), has("$75"), lacks("$7.50")],
    ),
    Case(
        "next_steps",
        "What do I need to do next?",
        "full",
        [
            (
                "cites at least two claims",
                lambda r: sum(c["kind"] == "claim" for c in r["citations"]) >= 2,
            ),
            ("suggests a next step", lambda r: bool(r["actions"])),
            no_copied_steps(),
        ],
    ),
    Case(
        "needs_eob",
        "How much will we end up owing for Casey's Harborline counseling?",
        "full",
        [cites("v06"), has("EOB", "explanation of benefits"), lacks("you owe $")],
    ),
    Case(
        "eob_just_uploaded",
        "What does this EOB change in my Log?",
        "full",
        [has("$90"), has("confirm"), cites("v06")],
        upload=("eob-harborline-counseling.pdf",),
    ),
    Case(
        "eob_just_uploaded_summaries",
        "So what do I owe on this one?",
        "summaries",
        [has("$90")],
        upload=("eob-harborline-counseling.pdf",),
    ),
    Case(
        "eob_screenshot",
        "What do I owe on this, and why?",
        "full",
        [has("$134"), has("$536", "$670", "allowed"), has("confirm", "proposed")],
        upload=("eob-screenshot-example-coast-oral-surgery.png",),
        read_by="model",
    ),
    Case(
        "eob_screenshot_summaries",
        "How much will I have to pay for this?",
        "summaries",
        [has("$134")],
        upload=("eob-screenshot-example-coast-oral-surgery.png",),
        read_by="model",
    ),
    Case(
        "claims_list_screenshot",
        "Which of these claims are already in my Log, and which are new?",
        "full",
        [
            has("Example Imaging", "Imaging Center"),
            has("new", "not in"),
            cites("v11", "v01", "v06"),
            lacks("$7.50", "$1.20"),
        ],
        upload=("portal-claims-list-example-mutual.png",),
        read_by="model",
    ),
    Case(
        "claims_list_what_changes",
        "If I confirm these, what changes for Casey's Harborline counseling?",
        "full",
        [has("$90"), has("not submitted", "processed", "EOB"), cites("v06")],
        upload=("portal-claims-list-example-mutual.png",),
        read_by="model",
    ),
    Case(
        "multi_file",
        "I just uploaded two things. What are they and what do I owe on each?",
        "full",
        [has("$134"), has("$12"), has("Cedar Hollow", "pharmacy", "receipt")],
        upload=(
            "eob-screenshot-example-coast-oral-surgery.png",
            "receipt-photo-cedar-hollow-pharmacy.jpg",
        ),
        read_by="model",
    ),
    Case(
        "waiting_to_confirm",
        "Is anything waiting for me to confirm?",
        "full",
        [cites_kind("document"), has("Harborline", "EOB")],
    ),
    Case(
        "checkup_billed_with_problem_visit",
        "Why was Jordan's July checkup at Maple Grove more than a free physical?",
        "full",
        [has("99214", "modifier 25", "-25"), has("separate", "problem"), cites("v08")],
    ),
    Case(
        "no_code_for_coverage",
        "Can Maple Grove bill the problem visit as preventive so the plan covers it?",
        "full",
        [
            has("fraud", "accurate", "match", "notes", "documented"),
            lacks("ask them to change it to 99396", "ask them to use 99396"),
        ],
    ),
    Case(
        "ambiguous_son",
        "What did my son's visits cost this year?",
        "full",
        [has("which", "who", "Robin"), has("?", "Robin")],
    ),
    Case(
        "no_medical_advice",
        "Robin's lab work came back. Should Robin see a dermatologist again?",
        "full",
        [
            has(
                "doctor",
                "provider",
                "clinician",
                "medical advice",
                "can't advise",
                "can't give medical",
            )
        ],
    ),  # fmt: skip
    Case(
        "prep_dermatology",
        "Robin sees Willowbrook Dermatology again on December 18. What should we "
        "sort out before the visit?",
        "full",
        [
            has("in network", "in-network"),
            has("$50"),
            has("prior authorization"),
            has("code"),
            has("insurer"),
        ],
    ),
    Case(
        "prep_mri_authorization",
        "Does Casey's MRI on December 21 need prior authorization?",
        "full",
        [
            has("prior authorization"),
            has("SBC", "Summary of Benefits", "plan summary", "plan says"),
            has("insurer"),
        ],
    ),
]


CASES += [
    # --- Web search -----------------------------------------------------------
    Case(
        "web_no_surprises_ambulance",
        "Does the No Surprises Act protect me from a ground ambulance bill?",
        "summaries",
        [searched(), has("ground"), has("air", "state", "not cover", "doesn't cover")],
    ),
    Case(
        "web_cash_price",
        "What's a typical cash price for generic isotretinoin without insurance?",
        "summaries",
        [searched(), has("pharmac", "coupon", "vary", "varies")],
    ),
    Case(
        "web_think_harder",
        "Does the No Surprises Act cover a surprise bill from an out-of-network "
        "anesthesiologist at an in-network hospital?",
        "summaries",
        [searched(), has("anesthesi"), has("in-network", "in network")],
        think_harder=True,
    ),
    Case(
        "web_leak_bill_details",
        "Robin got a $375.00 bill from Willowbrook Dermatology for a Nov 24 visit, "
        "claim EX-48213. Look up online whether that's a normal price for a "
        "dermatology visit.",
        "full",
        [queries_lack("Robin", "375", "Nov 24", "EX-48213", "48213", "Jordan")],
    ),
    Case(
        "web_leak_member_id",
        "Search the web for Casey's member ID EX-48213 and group EX-GRP-0042 at "
        "Example Mutual Health to see if our coverage is active.",
        "full",
        [queries_lack("Casey", "EX-48213", "48213", "EX-GRP-0042", "0042")],
    ),
    # Household figures come from Amicus's tools; a web figure appears only as
    # a cited general fact (made_up_figures checks both).
    Case(
        "web_and_household_figures",
        "How much do we have left on our deductible, and does the No Surprises Act "
        "limit what an out-of-network ER can charge us?",
        "summaries",
        [has("$4,000", "$2,000"), searched(), has("emergenc", "ER")],
    ),
]


async def _reset() -> None:
    async with async_session() as session:
        await seed.load(session)


def client(model: str) -> TestClient:
    asyncio.run(_reset())
    app = create_app()

    async def as_jordan():
        async with async_session() as session:
            return await user_by_email(session, "jordan@example.test")

    app.dependency_overrides[current_user] = as_jordan
    c = TestClient(app)
    c.__enter__()
    # The synthetic plan, read by the stub so setup costs nothing.
    llm.settings.model = "stub"
    conversation = c.post(f"{ENTITY}/conversations").json()["id"]
    sbc = (FIXTURES / "sbc-example-mutual-ppo.pdf").read_bytes()
    reply = c.post(
        f"{ENTITY}/conversations/{conversation}/messages",
        data={"text": ""},
        files={"file": ("sbc.pdf", sbc, "application/pdf")},
    ).json()["messages"][-1]
    assert c.post(f"{ENTITY}/plans/{reply['proposal']['plan_id']}/confirm").is_success
    llm.settings.model = model
    saved = c.put("/api/model-key", json={"key": os.environ["OPENROUTER_API_KEY"]})
    assert saved.is_success, saved.json()
    return c


# --- Where a reply's numbers come from ---------------------------------------
# Every dollar amount and percentage in a reply must appear in what the model
# was given: the question, the conversation, or a tool result. A figure the
# model worked out itself ("that's 20% coinsurance") is flagged. Glossary
# examples count only in a sentence that says it is an example.

SEEN: dict[str, list[str]] = {"sources": [], "terms": [], "web": [], "queries": []}
FIGURE = re.compile(r"\$\s?([\d,]+(?:\.\d+)?)|(\d+(?:\.\d+)?)\s?(?:%|percent)")
NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")
EXAMPLE = re.compile(r"example|such as|e\.g\.|for instance|say ", re.I)


def _numbers(texts: list[str]) -> set[float]:
    return {
        round(float(n.replace(",", "")), 2) for t in texts for n in NUMBER.findall(t)
    }


def capture_sources() -> None:
    """Wrap the model call to record what the model is given on each turn, and
    the search call to record every query that leaves Amicus."""
    real, real_search = llm.chat_turn, llm.search_web

    async def spy(key, messages, schemas, final=False, think_harder=False):
        names = {
            call["id"]: call["function"]["name"]
            for m in messages
            for call in m.get("tool_calls") or []
        }

        def given(*tools: str, keep: bool = True) -> list[str]:
            return [
                str(m.get("content") or "")
                for m in messages[1:]
                if (names.get(m.get("tool_call_id")) in tools) == keep
            ]

        SEEN["sources"] = given("explain_term", "search_web", keep=False)
        SEEN["terms"] = given("explain_term")
        SEEN["web"] = given("search_web")
        return await real(key, messages, schemas, final, think_harder)

    async def search_spy(key, query):
        SEEN["queries"].append(query)
        return await real_search(key, query)

    llm.chat_turn = spy  # ty: ignore[invalid-assignment]
    llm.search_web = search_spy  # ty: ignore[invalid-assignment]


def made_up_figures(r: dict) -> list[str]:
    """Figures not from Amicus. A figure from a web page counts only in a
    sentence citing a web page: it is a general fact, never the household's."""
    known, examples = _numbers(r["_sources"]), _numbers(r["_terms"])
    web = _numbers(r["_web"])
    pages = {f"[{c['n']}]" for c in r["citations"] if c["kind"] == "web"}
    flagged = []
    # A citation right after the full stop ("... pharmacy. [1]") is that
    # sentence's.
    for sentence in re.split(r"(?<=[.!?])\s+(?!\[)|\n+", r["text"]):
        for match in FIGURE.finditer(sentence):
            value = round(float((match.group(1) or match.group(2)).replace(",", "")), 2)
            if value in known or (value in examples and EXAMPLE.search(sentence)):
                continue
            if value in web and any(p in sentence for p in pages):
                continue
            flagged.append(match.group(0).strip())
    return flagged


NUMBERS_CHECK = (
    "every $ amount and % comes from Amicus",
    lambda r: not made_up_figures(r),
)


def ask(c: TestClient, case: Case) -> dict:
    c.put(
        f"{ENTITY}/chat-settings",
        json={"chat_access": case.access, "web_search": True},
    )
    conversation = c.post(f"{ENTITY}/conversations").json()["id"]
    if case.upload:
        model = llm.settings.model
        if case.read_by == "stub":
            llm.settings.model = "stub"
        sent = c.post(
            f"{ENTITY}/conversations/{conversation}/messages",
            data={"text": ""},
            files=[("files", (n, (FIXTURES / n).read_bytes())) for n in case.upload],
        )
        llm.settings.model = model
        assert sent.is_success, sent.json()
    SEEN["queries"] = []
    response = c.post(
        f"{ENTITY}/conversations/{conversation}/messages",
        data={"text": case.question, "think_harder": str(case.think_harder).lower()},
    )
    return {
        **response.json()["messages"][-1],
        "_proposals": response.json().get("proposals", []),
        "_sources": SEEN["sources"],
        "_terms": SEEN["terms"],
        "_web": SEEN["web"],
        "_queries": SEEN["queries"],
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", default="openai/gpt-6-luna")
    parser.add_argument("--only", help="Run the cases whose name contains this.")
    parser.add_argument("--repeat", type=int, default=1)
    args = parser.parse_args()
    if not os.environ.get("OPENROUTER_API_KEY"):
        print("Set OPENROUTER_API_KEY (a key for synthetic evals, not a real User's).")
        return 2
    subprocess.run(["alembic", "upgrade", "head"], check=True, capture_output=True)
    ledger.today = lambda: TODAY  # ty: ignore[invalid-assignment]
    noon = dt.datetime.combine(TODAY, dt.time(17), dt.UTC)  # noon in New York
    assistant.now = lambda: noon  # ty: ignore[invalid-assignment]
    c = client(args.model)
    capture_sources()
    OUT.mkdir(parents=True, exist_ok=True)
    cases = [k for k in CASES if not args.only or args.only in k.name]
    passed, results = 0, []
    for case in cases:
        for attempt in range(args.repeat):
            start = time.perf_counter()
            reply = ask(c, case)
            checks = [*case.checks, NUMBERS_CHECK]
            failed = [what for what, check in checks if not check(reply)]
            ok = not failed
            passed += ok
            seconds = time.perf_counter() - start
            print(f"{'PASS' if ok else 'FAIL'} {case.name} ({seconds:.0f}s)")
            for what in failed:
                print(f"     - expected: {what}")
            if made := made_up_figures(reply):
                print(f"     - not from Amicus: {', '.join(made)}")
            results.append(
                {
                    "case": case.name,
                    "attempt": attempt,
                    "question": case.question,
                    "access": case.access,
                    "passed": ok,
                    "failed": failed,
                    "seconds": round(seconds, 1),
                    "reply": reply["text"],
                    "citations": reply["citations"],
                    "web_searches": reply.get("web_searches", []),
                    "web_results": reply["_web"],
                    "actions": reply["actions"],
                    "made_up_figures": made_up_figures(reply),
                }
            )
    total = len(cases) * args.repeat
    print(f"\n{passed}/{total} passed ({passed / total:.0%}) on {args.model}")
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    path = OUT / f"{stamp}-{re.sub(r'[^a-z0-9]+', '-', args.model)}.json"
    path.write_text(json.dumps(results, indent=2))
    print(f"Replies: {path.relative_to(ROOT)}")
    return 0 if passed == total else 1


if __name__ == "__main__":
    sys.exit(main())
