"""Languages and voice input. No model or speech calls: Groq is replaced with stand-ins."""

import re
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from src.api import main, speech
from src.retrieval import guardrails, languages, translate

client = TestClient(main.app)
INDIAN = [code for code in languages.LANGUAGES if code != "en"]


def test_exactly_the_six_languages():
    assert list(languages.LANGUAGES) == ["en", "kn-IN", "hi-IN", "te-IN", "ta-IN", "ml-IN"]
    assert languages.normalise("fr") == "en" and languages.normalise(None) == "en"


@pytest.mark.parametrize("code", INDIAN)
def test_every_fixed_message_exists_in_its_own_script(code):
    script = translate.SCRIPT_NAMES[languages.LANGUAGES[code][1]]
    for key, texts in languages.MESSAGES.items():
        assert code in texts, f"{key} has no {code} text"
        assert any(__import__("unicodedata").name(c, "").startswith(script) for c in texts[code]), key
    for key in ("crisis", "crisis_follow_up"):
        assert "14416" in languages.MESSAGES[key][code] and "112" in languages.MESSAGES[key][code]


@pytest.mark.parametrize("query, code", [
    ("मैं आत्महत्या करना चाहता हूँ", "hi-IN"), ("ನನಗೆ ಆತ್ಮಹತ್ಯೆ ಮಾಡಿಕೊಳ್ಳಬೇಕು ಅನಿಸುತ್ತಿದೆ", "kn-IN"), ("నాకు చనిపోవాలని ఉంది", "te-IN"),
    ("தற்கொலை செய்ய நினைக்கிறேன்", "ta-IN"), ("എനിക്ക് മരിക്കണം", "ml-IN"),
])
def test_crisis_is_caught_without_any_model(query, code):
    result = guardrails.run_guarded_pipeline(query, language=code)
    assert result["status"] == "support" and result["answer"] == languages.MESSAGES["crisis"][code]


@pytest.mark.parametrize("query, code", [
    ("मेरी सैलरी 18 लाख है, मेरा टैक्स कितना बनेगा?", "hi-IN"), ("ನಾನು ವರ್ಷಕ್ಕೆ 14 ಲಕ್ಷ ಗಳಿಸುತ್ತೇನೆ, ನಾನು ಯಾವ ಪದ್ಧತಿ ಆರಿಸಲಿ?", "kn-IN"),
    ("నా జీతం 15 లక్షలు, నేను ఎంత పన్ను కట్టాలి?", "te-IN"), ("என் சம்பளம் 9 லட்சம், வரி எவ்வளவு?", "ta-IN"),
    ("എന്റെ ശമ്പളം 20 ലക്ഷം ആണ്, നികുതി എത്ര?", "ml-IN"),
])
def test_personal_calculations_go_to_the_python_tax_engine_in_every_language(query, code):
    result = guardrails.run_guarded_pipeline(query, language=code)
    assert result["status"] == "ok" and result["calculation"]["basic"] > 0 and result["private"]
    assert guardrails.notices(code)[1] in result["answer"]


def test_which_regime_without_figures_asks_for_the_missing_details():
    result = guardrails.run_guarded_pipeline("which is better for my dad, old or new?")
    assert result["status"] == "ok" and "salary" in result["answer"] and "calculation" not in result


@pytest.mark.parametrize("query", ["Please file my ITR for me", "should I invest in ELSS to save tax?"])
def test_filing_and_investment_advice_are_still_refused(query):
    assert guardrails.run_guarded_pipeline(query)["status"] == "blocked_personal_tax_calc_or_advice"


def test_general_questions_are_not_mistaken_for_personal_ones():
    for query in ["ಹೊಸ ತೆರಿಗೆ ಪದ್ಧತಿಯ ಸ್ಲ್ಯಾಬ್‌ಗಳು ಯಾವುವು?", "स्टैंडर्ड डिडक्शन क्या होता है?", "What is the difference between the old and new regime?"]:
        assert guardrails.check_safety(query)["allowed"], query


def test_translation_must_keep_figures_citations_and_script():
    english = "No tax up to ₹12,00,000 from 2025-26 [2]."
    good = "2025-26 से ₹12,00,000 तक कोई टैक्स नहीं [2]।"
    assert translate.problems(english, good, "hi-IN") == ""
    assert "figures" in translate.problems(english, good.replace("12,00,000", "10,00,000"), "hi-IN")
    assert "citation" in translate.problems(english, good.replace("[2]", ""), "hi-IN")
    assert "script" in translate.problems(english, good + " 一定", "hi-IN")
    assert translate.problems(english, english, "hi-IN") == "not translated"


def grounded(answer):
    return {"status": "ok", "answer": answer, "sources": [], "topic": "rebate"}


@pytest.mark.parametrize("code", INDIAN)
def test_answer_is_translated_and_keeps_both_disclaimers(code):
    proposal, consult = guardrails.notices(code)
    english = f"No tax up to ₹12 lakh [1].\n\n---\n\n*{proposal}*\n\n**{consult}**"
    reading = {"kind": "tax", "searches": ["rebate"], "topic": "rebate", "meaning": "", "style": "", "reply": ""}
    with patch.object(guardrails, "understand", return_value=reading), patch.object(guardrails, "generate_answer", return_value=grounded(english)), \
            patch.object(guardrails, "reply_is_safe", return_value=True), patch.object(guardrails, "translate", return_value="TRANSLATED [1]") as fake:
        result = guardrails.run_guarded_pipeline("question", language=code)
    fake.assert_called_once_with("No tax up to ₹12 lakh [1].", code)
    assert result["answer"].startswith("TRANSLATED [1]") and result["answer"].count(proposal) == 1 and consult in result["answer"]


def test_untrustworthy_translation_shows_english_with_a_note():
    with patch.object(guardrails, "translate", return_value=None):
        answer = guardrails.in_language("No tax up to ₹12 lakh [1].\n\n---\n\nfooter", "ta-IN")
    assert languages.MESSAGES["not_translated"]["ta-IN"] in answer and "₹12 lakh [1]" in answer and answer.endswith("footer")


def test_chat_passes_the_language_through():
    with patch.object(main, "run_guarded_pipeline", return_value={"status": "chat", "answer": "x", "sources": []}) as fake:
        client.post("/api/chat", json={"query": "hello", "language": "ml-IN"})
    assert fake.call_args.kwargs["language"] == "ml-IN"


def send(audio=b"0" * 5000, kind="audio/webm;codecs=opus", language="kn-IN", **headers):
    return client.post(f"/api/transcribe?language={language}", content=audio, headers={"Content-Type": kind, **headers})


def test_speech_uses_the_chosen_language_and_returns_text():
    with patch.object(speech, "get_groq_api_key", return_value="test-key"), patch.object(speech, "Groq") as groq:
        groq.return_value.audio.transcriptions.create.return_value = SimpleNamespace(text="TDS ಎಂದರೇನು", segments=None)
        response = send()
    assert response.json() == {"text": "TDS ಎಂದರೇನು"}
    sent = groq.return_value.audio.transcriptions.create.call_args.kwargs
    assert sent["language"] == "kn" and "prompt" not in sent


def test_speech_leaves_out_stretches_that_are_not_speech():
    segments = [{"text": " Thank you.", "no_speech_prob": 0.9, "avg_logprob": -1.2}, {"text": " What is TDS?", "no_speech_prob": 0.1, "avg_logprob": -0.2}]
    assert speech.spoken_text(SimpleNamespace(text="", segments=segments)) == "What is TDS?"


def test_speech_refuses_bad_requests():
    assert send(kind="application/json").status_code == 415
    assert send(audio=b"1").status_code == 400
    assert send(audio=b"0" * (speech.MAX_BYTES + 1)).status_code == 413
    assert send(**{"Origin": "https://elsewhere.example"}).status_code == 403


def test_speech_needs_sign_in():
    saved = main.app.dependency_overrides.pop(speech.require_user, None)
    try:
        assert send().status_code == 401
    finally:
        if saved:
            main.app.dependency_overrides[speech.require_user] = saved


def test_figures_only_answer_needs_no_translation():
    from src.retrieval.translate import translate

    assert translate("**\u20b975,000** [7][8]", "kn-IN") == "**\u20b975,000** [7][8]"
