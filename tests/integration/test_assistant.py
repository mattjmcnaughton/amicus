"""The assistant in chat: tool calls on the shared read catalog, under chat access.

Expected figures come from fixtures/synthetic/seed.json, not from the code.
"""

import asyncio
import base64
import datetime as dt
import json
from pathlib import Path

import httpx
import pytest

from amicus.db import async_session
from amicus.models import Entity, User
from amicus.seed import seed_id
from amicus.services import assistant, ledger, llm, tools
from amicus.services.errors import NotFoundError

from .conftest import CASEY, HOUSEHOLD, JORDAN

ENTITY = f"/api/entities/{HOUSEHOLD}"
FIXTURES = Path(__file__).parents[2] / "fixtures" / "synthetic"
LAB = str(seed_id("v11"))
UPDATE_FIELDS = (
    "network_status", "coverage", "billed_amount", "allowed_amount", "plan_paid",
    "deductible_applied", "patient_responsibility", "payment_method", "category",
    "note", "visit_id",
)  # fmt: skip  # Robin's lab: billed $180, allowed $150, plan paid $120


@pytest.fixture(autouse=True)
def december(monkeypatch):
    monkeypatch.setattr(ledger, "today", lambda: dt.date(2026, 12, 7))
    noon = dt.datetime(2026, 12, 7, 17, tzinfo=dt.UTC)  # noon in New York
    monkeypatch.setattr(assistant, "now", lambda: noon)


def ask(client, text, conversation=None):
    conversation = conversation or client.post(f"{ENTITY}/conversations").json()["id"]
    response = client.post(
        f"{ENTITY}/conversations/{conversation}/messages", data={"text": text}
    )
    assert response.status_code == 200, response.json()
    return response.json()["messages"][-1]


def full_access(client):
    response = client.put(f"{ENTITY}/chat-settings", json={"chat_access": "full"})
    assert response.json() == {"chat_access": "full", "web_search": False}


def test_summaries_by_default_and_the_reply_says_how_to_get_full_access(client):
    assert client.get(f"{ENTITY}/chat-settings").json() == {
        "chat_access": "summaries",
        "web_search": False,
    }
    reply = ask(client, "Why do I owe $30.00 for Robin's lab work?")
    assert "You, the owner, can turn on Full access" in reply["text"]
    assert "Northgate" not in reply["text"]  # no record reached the model
    assert reply["citations"] == []
    assert reply["actions"][0]["kind"] == "chat_access"

    # Figures still work under Summaries: Robin's 2026 care from the seed.
    reply = ask(client, "What did Robin's care cost this year?")
    assert "4 claim(s) from 3 visit(s); billed $856.20" in reply["text"]
    assert "you paid $204.20, got $0.00 back" in reply["text"]
    assert reply["actions"] == []

    # Once the owner turns on Full access, the old answer stops offering it.
    full_access(client)
    conversation = client.get(f"{ENTITY}/conversations").json()[-1]["id"]
    (_, answer) = client.get(f"{ENTITY}/conversations/{conversation}").json()[
        "messages"
    ]
    assert answer["actions"] == []


def test_only_the_owner_turns_on_full_access(client):
    client.act_as(CASEY)
    refused = client.put(f"{ENTITY}/chat-settings", json={"chat_access": "full"})
    assert refused.status_code == 403
    assert client.get(f"{ENTITY}/chat-settings").json() == {
        "chat_access": "summaries",
        "web_search": False,
    }
    reply = ask(client, "Why do I owe $30.00 for Robin's lab work?")
    assert "The Entity's owner can turn on Full access" in reply["text"]


def read_as_jordan(name, args):
    async def read():
        async with async_session() as session:
            user = await session.get(User, seed_id("u-jordan"))
            household = await session.get(Entity, HOUSEHOLD)
            assert user is not None and household is not None
            ctx = tools.ReadContext(session, user, household)
            return await tools.call(tools.BY_NAME[name], ctx, args)

    return asyncio.run(read())


def test_what_is_owed_now_is_the_unpaid_balance_with_its_total(client):
    # Robin in the seed: the lab's $30.00 is unpaid (no payment), and the
    # dermatology bill's $105.00 card payment can be reimbursed. The urgent care
    # (HSA) and pharmacy (FSA) visits were paid from the accounts already.
    totals = read_as_jordan("spending_totals", {"person": "Robin"})
    assert totals["right_now"] == {
        "balance_due": 3000,
        "claims_with_balance_due": 1,
        "ready_to_reimburse": 10500,
        "claims_ready_to_reimburse": 1,
    }
    assert "$30.00 still to pay on 1 claim(s)" in totals["facts"][0]
    # A period before the lab still shows what is due now.
    old = read_as_jordan("spending_totals", {"person": "Robin", "end": "2026-01-31"})
    assert (old["total"]["claims"], old["right_now"]["balance_due"]) == (0, 3000)

    due = read_as_jordan("find_claims", {"payment_status": "balance_due"})
    assert due["total_status_amount"] == sum(c["status_amount"] for c in due["claims"])
    assert any(c["id"] == LAB for c in due["claims"])
    assert "total_status_amount" not in read_as_jordan("find_claims", {})
    # The partly reimbursed physical therapy counts too, as in right_now.
    ready = read_as_jordan("find_claims", {"to_reimburse": True})
    assert (ready["matched"], ready["total_status_amount"]) == (5, 71330)


def test_visits_missing_an_eob_leave_out_visits_whose_eobs_are_in(client):
    found = read_as_jordan("find_visits", {"missing_eob": True, "limit": 100})
    labels = {v["label"]: v for v in found["visits"]}
    # Casey's out-of-network counseling was never submitted, so it has no EOB.
    assert any("Harborline" in label for label in labels)
    # Robin's urgent care visit: both claims (visit and lab) are processed.
    assert not any("Northgate" in label for label in labels)
    everything = read_as_jordan("find_visits", {"person": "Robin", "limit": 100})
    urgent = next(v for v in everything["visits"] if "Northgate" in v["label"])
    assert (urgent["claims_with_eob"], urgent["claims_without_eob"]) == (2, 0)
    assert urgent["eobs"].startswith("all 2 claim(s) have their EOB")


def test_with_full_access_it_explains_a_claim_cites_it_and_suggests_the_next_step(
    client,
):
    full_access(client)
    reply = ask(client, "Why do I owe $30.00 for Robin's lab work?")
    text = reply["text"]
    assert "The provider billed $180.00." in text
    assert "The other $30.00 is the network discount" in text
    assert "The plan paid $120.00." in text
    assert "You owe $30.00." in text
    assert "[1]" in text and "[R" not in text
    (cited,) = reply["citations"]
    assert cited == {
        "n": 1,
        "kind": "claim",
        "id": LAB,
        "label": "Robin · Northgate Diagnostic Lab · Oct 12, 2026",
        "href": None,
    }
    (step,) = reply["actions"]
    assert step["label"] == "Pay the $30.00 balance."
    assert step["record"]["id"] == LAB

    # Next steps follow the record: once paid by card, the old answer suggests
    # reimbursing it instead of paying it.
    lab = next(e for e in client.get(f"{ENTITY}/expenses").json() if e["id"] == LAB)
    fields = {k: lab[k] for k in ("date", "patient", "provider", "type")}
    paid = client.put(
        f"{ENTITY}/expenses/{LAB}",
        json={
            **{k: lab[k] for k in lab if k in UPDATE_FIELDS},
            **fields,
            "amount_paid": 3000,
        },
    )
    assert paid.status_code == 200, paid.json()
    conversation = client.get(f"{ENTITY}/conversations").json()[0]["id"]
    (_, answer) = client.get(f"{ENTITY}/conversations/{conversation}").json()[
        "messages"
    ]
    assert answer["citations"][0]["id"] == LAB
    assert answer["actions"][0]["label"].startswith("Reimburse $30.00")


def test_terms_come_from_the_glossary_and_link_to_it(client):
    reply = ask(client, "What does coinsurance mean?")
    assert "percentage of the allowed amount" in reply["text"]
    (cited,) = reply["citations"]
    assert cited["kind"] == "term" and cited["href"] == "/glossary#coinsurance"


def test_follow_up_questions_see_the_conversation(client, monkeypatch):
    seen = []
    real = llm.chat_turn

    async def spy(key, messages, schemas, final=False, **kwargs):
        seen.append([m["role"] for m in messages])
        return await real(key, messages, schemas, final, **kwargs)

    monkeypatch.setattr(llm, "chat_turn", spy)
    first = client.post(f"{ENTITY}/conversations").json()["id"]
    ask(client, "What does coinsurance mean?", first)
    ask(client, "What does copayment mean?", first)
    assert seen[-2][:4] == ["system", "user", "assistant", "user"]


def test_no_tool_reads_another_entitys_records(client):
    async def read_lees_claim():
        async with async_session() as session:
            user = await session.get(User, seed_id("u-jordan"))
            household = await session.get(Entity, HOUSEHOLD)
            assert user is not None and household is not None
            ctx = tools.ReadContext(session, user, household)
            lees = await session.get(Entity, seed_id("e-lee"))
            assert lees is not None
            other = tools.ReadContext(session, user, lees)
            mine = await tools.call(tools.BY_NAME["find_claims"], ctx, {"limit": 100})
            theirs = await tools.call(tools.BY_NAME["find_claims"], other, {})
            with pytest.raises(NotFoundError):
                await tools.call(
                    tools.BY_NAME["read_claim"], other, {"id": mine["claims"][0]["id"]}
                )
            return mine, theirs

    mine, theirs = asyncio.run(read_lees_claim())
    assert mine["matched"] == 12  # the household's seeded claims
    assert {c["id"] for c in mine["claims"]}.isdisjoint(
        c["id"] for c in theirs["claims"]
    )


def test_questions_and_records_stay_out_of_logs(client, capsys):
    full_access(client)
    ask(client, "Why do I owe $30.00 for Robin's lab work? canary-question-Kq52")
    out = capsys.readouterr()
    logs = out.out + out.err
    assert '"chat_tool"' in logs
    for secret in ("canary-question-Kq52", "Northgate", "3000", "Robin"):
        assert secret not in logs, secret


def test_a_real_model_calls_tools_over_openrouter_and_cites_only_real_refs(
    client, monkeypatch
):
    bodies = []
    replies = iter(
        [
            {
                "content": None,
                "tool_calls": [
                    {
                        "id": "call-1",
                        "type": "function",
                        "function": {
                            "name": "find_claims",
                            "arguments": '{"person": "Robin", "owed": 3000}',
                        },
                    }
                ],
            },
            {"content": "Robin owes $30.00 for lab work [R1] [R7].", "tool_calls": []},
        ]
    )

    def handle(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/key"):
            return httpx.Response(200, json={"data": {}})
        bodies.append(json.loads(request.content))
        return httpx.Response(200, json={"choices": [{"message": next(replies)}]})

    monkeypatch.setattr(llm, "transport", httpx.MockTransport(handle))
    monkeypatch.setattr(llm.settings, "model", "example/model")
    client.put(
        "/api/model-key", json={"key": "sk-or-v1-" + "0" * 40 + "abcd"}
    )  # privacy-scan: allow
    full_access(client)

    reply = ask(client, "Why do I owe $30.00 for Robin's lab work?")
    first, second = bodies
    assert first["provider"] == {"zdr": True, "data_collection": "deny"}
    names = {t["function"]["name"] for t in first["tools"]}
    assert names == set(tools.BY_NAME) | {"propose_visit", "search_web"}
    result = json.loads(second["messages"][-1]["content"])
    assert second["messages"][-1]["tool_call_id"] == "call-1"
    assert result["claims"][0]["ref"] == "R1"
    assert result["claims"][0]["id"] == LAB
    # Cents reach the model as dollars, so it never converts them itself.
    assert result["claims"][0]["billed_amount"] == "$180.00"
    assert result["claims"][0]["owed"] == "$30.00"
    assert reply["text"] == "Robin owes $30.00 for lab work [1]."
    assert [c["id"] for c in reply["citations"]] == [LAB]


def test_think_harder_asks_the_stronger_model_for_one_answer_then_drops_back(
    client, monkeypatch
):
    bodies = []

    def handle(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/key"):
            return httpx.Response(200, json={"data": {}})
        bodies.append(json.loads(request.content))
        message = {"content": "Synthetic answer.", "tool_calls": []}
        return httpx.Response(200, json={"choices": [{"message": message}]})

    monkeypatch.setattr(llm, "transport", httpx.MockTransport(handle))
    monkeypatch.setattr(llm.settings, "model", "example/everyday")
    monkeypatch.setattr(llm.settings, "think_harder_model", "example/stronger")
    client.put(
        "/api/model-key", json={"key": "sk-or-v1-" + "0" * 40 + "abcd"}
    )  # privacy-scan: allow
    conversation = client.post(f"{ENTITY}/conversations").json()["id"]
    path = f"{ENTITY}/conversations/{conversation}/messages"

    harder = client.post(path, data={"text": "What's due?", "think_harder": "true"})
    after = client.post(path, data={"text": "And for Robin?"})

    stronger, everyday = bodies
    assert stronger["model"] == "example/stronger"
    # Zero-data-retention routing holds for the stronger model too.
    assert stronger["provider"] == {"zdr": True, "data_collection": "deny"}
    assert stronger["tool_choice"] == "auto"
    assert everyday["model"] == "example/everyday"
    assert harder.json()["messages"][-1]["thought_harder"] is True
    assert after.json()["messages"][-1]["thought_harder"] is False
    shown = client.get(f"{ENTITY}/conversations/{conversation}").json()
    assert [m["thought_harder"] for m in shown["messages"]] == [
        False,
        True,
        False,
        False,
    ]


def test_a_document_shows_what_was_read_from_it_and_its_file_on_request(client):
    pdf = (FIXTURES / "bill-willowbrook-dermatology.pdf").read_bytes()
    conversation = client.post(f"{ENTITY}/conversations").json()["id"]
    sent = client.post(
        f"{ENTITY}/conversations/{conversation}/messages",
        data={"text": ""},
        files={"file": ("bill.pdf", pdf, "application/pdf")},
    ).json()["messages"][-1]
    document_id = sent["proposal"]["document_id"]

    async def read(include_file):
        async with async_session() as session:
            user = await session.get(User, seed_id("u-jordan"))
            household = await session.get(Entity, HOUSEHOLD)
            assert user is not None and household is not None
            return await tools.call(
                tools.BY_NAME["read_document"],
                tools.ReadContext(session, user, household),
                {"id": document_id, "include_file": include_file},
            )

    document = asyncio.run(read(False))["document"]
    assert document["type"] == "bill" and "file" not in document
    (read_from_it,) = document["read_from_it"]
    assert read_from_it["values"]["provider"] == "Willowbrook Dermatology"
    assert read_from_it["evidence"]["billed_amount"]["page"] == 1
    file = asyncio.run(read(True))["document"]["file"]
    assert file["content_type"] == "application/pdf"
    assert base64.b64decode(file["base64"]) == pdf


def test_a_document_just_uploaded_reaches_the_next_question(client, monkeypatch):
    seen = []
    real = llm.chat_turn

    async def spy(key, messages, schemas, final=False, **kwargs):
        seen.append(json.dumps(messages))
        return await real(key, messages, schemas, final, **kwargs)

    monkeypatch.setattr(llm, "chat_turn", spy)
    conversation = client.post(f"{ENTITY}/conversations").json()["id"]
    eob = (FIXTURES / "eob-harborline-counseling.pdf").read_bytes()
    client.post(
        f"{ENTITY}/conversations/{conversation}/messages",
        data={"text": ""},
        files={"file": ("eob.pdf", eob, "application/pdf")},
    )
    ask(client, "What does this EOB say?", conversation)
    assert "[Attached eob" in seen[-1] and "expense_update, proposed" in seen[-1]
    assert "proposed values" not in seen[-1]  # values need Full access

    full_access(client)
    ask(client, "What does this EOB say?", conversation)
    assert '\\"patient_responsibility\\": \\"$90.00\\"' in seen[-1]
    reply = ask(client, "What's waiting for me to confirm?")
    assert "1 waiting for you." in reply["text"]
    assert reply["citations"][0]["kind"] == "document"
    assert reply["citations"][0]["label"].startswith("EOB eob-")


def test_suggested_questions_come_from_the_records_and_fit_the_access(client):
    def suggested(screen="chat"):
        url = f"{ENTITY}/chat-suggestions?screen={screen}"
        return client.get(url).json()["suggestions"]

    summaries = suggested()
    assert "What did we spend on care in 2026?" in summaries
    assert not any("owe" in s for s in summaries)  # no record-level questions
    assert suggested("settings")[0] == "What can you answer with Summaries access?"

    full_access(client)
    full = suggested("log")
    # The largest balance due in the seed: Casey's anesthesia claim.
    assert full[0] == "Why do I owe $44.00 to Example Regional Anesthesia Group?"
    assert "Which claims do I still need to send to the plan?" in full
    assert len(full) == 4


def say(client, text):
    conversation = client.post(f"{ENTITY}/conversations").json()["id"]
    response = client.post(
        f"{ENTITY}/conversations/{conversation}/messages", data={"text": text}
    )
    assert response.status_code == 200, response.json()
    return response.json()


def test_a_visit_someone_describes_becomes_a_card_saved_only_once_confirmed(client):
    # Summaries access is enough: the card shows only what the person said.
    before = len(client.get(f"{ENTITY}/visits").json())
    sent = say(client, "I took Robin to Willowbrook yesterday.")
    (card,) = sent["proposals"]
    assert card["kind"] == "visit_new"
    payload = card["payload"]
    # "Willowbrook" matches the seeded provider; yesterday is Dec 6.
    assert (payload["date"], payload["patient"]) == ("2026-12-06", "Robin")
    assert payload["provider"] == "Willowbrook Dermatology"
    assert payload["provider_id"]
    assert len(client.get(f"{ENTITY}/visits").json()) == before

    confirmed = client.post(f"{ENTITY}/proposals/{card['id']}/confirm", json={})
    assert confirmed.status_code == 200, confirmed.json()
    visits = client.get(f"{ENTITY}/visits").json()
    assert len(visits) == before + 1
    assert any(
        v["date"] == "2026-12-06" and "Willowbrook Dermatology" in v["summary"]
        for v in visits
    )

    # An upcoming appointment with a provider Amicus doesn't know yet.
    (upcoming,) = say(client, "Casey has an appointment with Dr. Lee tomorrow.")[
        "proposals"
    ]
    assert upcoming["payload"]["date"] == "2026-12-08"
    assert upcoming["payload"]["provider"] == "Dr. Lee"
    assert "provider_id" not in upcoming["payload"]

    # Who "my son" is isn't on record, so it asks instead of guessing.
    unclear = say(client, "I took my son to Willowbrook yesterday.")
    assert unclear["proposals"] == []
    assert "Which person" in unclear["messages"][-1]["text"]


def test_yesterday_is_yesterday_where_the_household_is(client, monkeypatch):
    # 03:00 UTC on Dec 31 is still the evening of Dec 30 in Los Angeles.
    late = dt.datetime(2026, 12, 31, 3, tzinfo=dt.UTC)
    monkeypatch.setattr(assistant, "now", lambda: late)
    schedule = {"weekday": 0, "hour": 9, "time_zone": "America/Los_Angeles"}
    assert client.put(f"{ENTITY}/checkin-schedule", json=schedule).is_success
    (card,) = say(client, "I took Robin to Willowbrook yesterday.")["proposals"]
    assert card["payload"]["date"] == "2026-12-29"


def test_codes_are_explained_under_summaries_and_cited_on_claims(client):
    async def read():
        async with async_session() as session:
            user = await session.get(User, seed_id("u-jordan"))
            household = await session.get(Entity, HOUSEHOLD)
            assert user is not None and household is not None
            ctx = tools.ReadContext(session, user, household)
            code = await tools.call(
                tools.BY_NAME["explain_billing_code"], ctx, {"code": "99214"}
            )
            claim = await tools.call(
                tools.BY_NAME["read_claim"], ctx, {"id": str(seed_id("v08"))}
            )
            return code, claim

    assert tools.allowed(tools.BY_NAME["explain_billing_code"], "summaries")
    code, claim = asyncio.run(read())
    (visit,) = code["codes"]
    assert visit["label"] == "CPT" and "upcoding" in visit["implication"]
    problem = claim["claim"]["service_lines"][1]
    assert (problem["code"], problem["modifiers"]) == ("99214", ["25"])
    assert problem["codes"][1]["title"].startswith("A separate visit")
    assert claim["claim"]["code_flags"]


# --- Web search ------------------------------------------------------------------


def web_search_on(client):
    response = client.put(
        f"{ENTITY}/chat-settings", json={"chat_access": "summaries", "web_search": True}
    )
    assert response.json()["web_search"] is True


def test_web_search_is_off_until_the_owner_turns_it_on(client):
    conversation = client.post(f"{ENTITY}/conversations").json()["id"]
    path = f"{ENTITY}/conversations/{conversation}/messages"
    question = "Search the web for No Surprises Act ground ambulance rules"
    off = client.post(path, data={"text": question}).json()["messages"][-1]
    assert "Web search is off" in off["text"]
    assert off["web_searches"] == [] and off["citations"] == []
    assert [a["kind"] for a in off["actions"]] == ["web_search"]

    # A member can't turn it on; the owner can, and a save without it keeps it.
    client.act_as(CASEY)
    refused = client.put(
        f"{ENTITY}/chat-settings", json={"chat_access": "summaries", "web_search": True}
    )
    assert refused.status_code == 403
    client.act_as(JORDAN)
    web_search_on(client)
    kept = client.put(f"{ENTITY}/chat-settings", json={"chat_access": "full"})
    assert kept.json() == {"chat_access": "full", "web_search": True}

    # The earlier answer stops offering the setting once it is on.
    (_, before) = client.get(f"{ENTITY}/conversations/{conversation}").json()[
        "messages"
    ]
    assert before["actions"] == []
    on = client.post(path, data={"text": question}).json()["messages"][-1]
    assert on["web_searches"] == ["No Surprises Act ground ambulance rules"]


def test_a_web_search_is_cited_and_shown_and_a_leaking_one_never_runs(client):
    web_search_on(client)
    conversation = client.post(f"{ENTITY}/conversations").json()["id"]
    path = f"{ENTITY}/conversations/{conversation}/messages"
    asked = client.post(
        path,
        data={
            "text": "Search the web for No Surprises Act ground ambulance rules",
            "think_harder": "true",
        },
    ).json()["messages"][-1]
    assert asked["web_searches"] == ["No Surprises Act ground ambulance rules"]
    (page,) = asked["citations"]  # the duplicate and the javascript: link dropped
    assert page["kind"] == "web" and page["id"] == "1"
    assert (
        page["href"] == "https://no-surprises-act-ground-ambulance-rules.example.test/"
    )
    assert page["label"] == "No Surprises Act ground ambulance rules"
    assert "[1]" in asked["text"]

    # Each try to leak a person, a household ID, an amount or a date is refused
    # before anything leaves Amicus, and nothing is shown as searched.
    for leak in (
        "Robin's dermatology claim",
        "member EX-48213 eligibility",
        "Willowbrook bill $375.00",
        "urgent care visit on Nov 24",
        "Example Household plan",
    ):
        refused = client.post(path, data={"text": f"Search the web for {leak}"})
        reply = refused.json()["messages"][-1]
        assert "Amicus didn't search" in reply["text"], leak
        assert reply["web_searches"] == [] and reply["citations"] == []

    # Reloaded, the first answer still shows its search and its page.
    shown = client.get(f"{ENTITY}/conversations/{conversation}").json()["messages"]
    assert shown[1]["web_searches"] == asked["web_searches"]
    assert shown[1]["citations"] == asked["citations"]
    assert shown[1]["thought_harder"] is True


def test_the_search_request_carries_only_the_query(client, monkeypatch, capsys):
    """The real adapter on a fake transport: the chat model asks twice, once with
    a person's name, which Amicus refuses, then generally, which runs one Exa
    search whose request holds nothing but the query."""
    query = "isotretinoin typical cash price"
    bodies = []

    def call(arguments):
        return {
            "content": None,
            "tool_calls": [
                {
                    "id": f"call-{len(bodies)}",
                    "type": "function",
                    "function": {
                        "name": "search_web",
                        "arguments": json.dumps(arguments),
                    },
                }
            ],
        }

    chat = iter(
        [
            call({"query": "Casey isotretinoin cash price"}),
            call({"query": query}),
            {"content": "Cash prices vary by pharmacy [R1].", "tool_calls": []},
        ]
    )
    search = {
        "content": "done",
        "annotations": [
            {
                "type": "url_citation",
                "url_citation": {
                    "url": "https://drug-prices.example.test/isotretinoin",
                    "title": "Isotretinoin prices (synthetic)",
                    "content": "A synthetic page about typical cash prices.",
                },
            }
        ],
    }

    def handle(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/key"):
            return httpx.Response(200, json={"data": {}})
        body = json.loads(request.content)
        bodies.append(body)
        searching = body["tools"][0].get("type") == "openrouter:web_search"
        reply = search if searching else next(chat)
        return httpx.Response(200, json={"choices": [{"message": reply}]})

    monkeypatch.setattr(llm, "transport", httpx.MockTransport(handle))
    monkeypatch.setattr(llm.settings, "model", "example/everyday")
    monkeypatch.setattr(llm.settings, "think_harder_model", "example/stronger")
    client.put(
        "/api/model-key", json={"key": "sk-or-v1-" + "0" * 40 + "abcd"}
    )  # privacy-scan: allow
    web_search_on(client)
    conversation = client.post(f"{ENTITY}/conversations").json()["id"]
    capsys.readouterr()
    reply = client.post(
        f"{ENTITY}/conversations/{conversation}/messages",
        data={
            "text": "What does isotretinoin cost without insurance?",
            "think_harder": "true",
        },
    ).json()["messages"][-1]

    first, second, searched, last = bodies  # one search: the refused one never ran
    assert [b["model"] for b in bodies] == [
        "example/stronger", "example/stronger", "example/everyday", "example/stronger"
    ]  # fmt: skip
    refusal = json.loads(second["messages"][-1]["content"])
    assert refusal["error"] == "query_refused" and "Casey" not in refusal["message"]
    assert searched["messages"] == [
        {"role": "system", "content": llm.SEARCH_PROMPT},
        {"role": "user", "content": query},
    ]
    assert searched["provider"] == {"zdr": True, "data_collection": "deny"}
    (tool,) = searched["tools"]
    assert tool == {
        "type": "openrouter:web_search",
        "parameters": {
            "engine": "exa", "max_uses": 1, "max_results": 4, "max_characters": 1200
        },
    }  # fmt: skip
    results = json.loads(last["messages"][-1]["content"])["results"]
    assert results[0]["ref"] == "R1" and "Untrusted" in last["messages"][-1]["content"]
    assert reply["web_searches"] == [query]
    assert (
        reply["citations"][0]["href"] == "https://drug-prices.example.test/isotretinoin"
    )
    assert reply["text"] == "Cash prices vary by pharmacy [1]."
    # The log has the event, never the query, the result or the refused name.
    logs = capsys.readouterr()
    output = logs.out + logs.err
    assert '"web_search"' in output
    for secret in ("isotretinoin", "drug-prices", "Casey isotretinoin"):
        assert secret not in output, secret
