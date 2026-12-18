"""Ask TaxSaathi hands personal calculations to the Python engine and only lets the model explain the result."""

import pytest
from fastapi.testclient import TestClient

from src.api.main import app
from src.retrieval import generator, guardrails, tax_chat

run = guardrails.run_guarded_pipeline


@pytest.mark.parametrize("text, expected", [
    ("My annual salary is ₹6 lakh. Do I need to pay income tax?", {"salary": 600_000}),
    ("My monthly salary is ₹75,000. Calculate my annual income tax.", {"salary": 900_000}),
    ("I earn ₹1 lakh per month. What is my estimated tax?", {"salary": 1_200_000}),
    ("My salary is 8.5 LPA", {"salary": 850_000}),
    ("I earn 14 lakh a year, I am 62, 80C 1.5 lakh and health insurance 25000, TDS 50000", {"salary": 1_400_000, "other_80c": 150_000, "health_self": 25_000, "tds": 50_000, "age_category": "60to79"}),
    ("salary 10 lakh, hra 2 lakh, rent 15000 per month, metro, nps 50000 and home loan interest 2 lakh",
     {"salary": 1_000_000, "hra": 200_000, "rent_paid": 180_000, "nps_self": 50_000, "home_loan_interest_self": 200_000, "metro": True}),
    ("salary Rs. 75,000 monthly bonus 1 lakh", {"salary": 900_000, "bonus": 100_000}),
    ("FY 2024-25 salary 9 lakh", {"salary": 900_000, "tax_year": "2024-25"}),
    ("AY 2025-26 salary 9 lakh", {"salary": 900_000, "tax_year": "2024-25"}),
    ("I am an NRI earning 30 lakh", {"salary": 3_000_000, "residency": "non_resident"}),
])
def test_figures_are_read_from_the_message(text, expected):
    assert tax_chat.extract_facts(text) == expected


def test_nothing_is_invented_for_what_was_not_said():
    facts = tax_chat.extract_facts("Which is better for me, old or new tax regime?")
    assert facts == {}
    assert "salary" in run("Which is better for me, old or new tax regime?")["answer"]


def test_a_salary_question_is_answered_from_the_engine():
    result = run("If my salary is ₹10 lakh, how much tax will I pay?")
    assert result["status"] == "ok" and "₹9,25,000" in result["answer"] and "₹1,06,600" in result["answer"]
    assert "What I assumed" in result["answer"] and "Consult a tax professional for your situation." in result["answer"]
    assert "not by the AI model" in result["answer"] and "estimate" in result["answer"]


def test_follow_up_details_update_the_same_calculation():
    first = run("I earn 14 lakh a year, what is my tax?")
    turn = {"question": "I earn 14 lakh a year, what is my tax?", "answer": first["answer"], "topic": ""}
    second = run("I am 62 and invest 1.5 lakh in PPF, health insurance 25000", session_context={"history": [turn]})
    assert second["calculation"]["ppf"] == 150_000 and second["calculation"]["age_category"] == "60to79" and second["calculation"]["basic"] == 1_400_000


def test_ctc_is_explained_not_treated_as_income():
    result = run("My CTC is ₹15 lakh. How do I calculate my taxable salary?")
    assert "CTC is not your taxable income" in result["answer"] and "calculation" not in result


def test_unsupported_year_is_refused_plainly():
    assert "verified" in run("My salary is 9 lakh in FY 2022-23, what is my tax?")["answer"]


def test_general_questions_are_not_hijacked():
    assert tax_chat.respond("What is Section 80C?", None, "en", False) is None
    assert tax_chat.respond("Explain income tax slabs in simple English", None, "en", False) is None


def test_the_model_cannot_add_figures(monkeypatch):
    facts = "New Tax Regime: estimated tax ₹26,000. Old Tax Regime: estimated tax ₹1,06,600."

    class Reply:
        def __init__(self, text): self.choices = [type("C", (), {"message": type("M", (), {"content": text})()})()]

    def fake(text):
        class Groq:
            def __init__(self, **kw): self.chat = type("Chat", (), {"completions": type("Comp", (), {"create": staticmethod(lambda **kw: Reply(text))})()})()
        return Groq

    monkeypatch.setattr(tax_chat, "get_groq_api_key", lambda: "key")
    monkeypatch.setattr(generator, "Groq", fake("The new regime costs ₹26,000 against ₹1,06,600 in the old one."))
    assert "₹26,000" in tax_chat.explain(facts)
    monkeypatch.setattr(generator, "Groq", fake("You would pay ₹30,000 under the new regime."))
    assert tax_chat.explain(facts) is None
    monkeypatch.setattr(generator, "Groq", fake("The old one costs ₹1,06,600. You should buy an ELSS fund."))
    assert tax_chat.explain(facts) is None


def test_calculations_are_not_saved_to_the_history():
    client = TestClient(app)
    reply = client.post("/api/chat", json={"query": "My salary is 12 lakh, calculate my tax"}).json()
    assert reply["status"] == "ok" and "conversation_id" not in reply
