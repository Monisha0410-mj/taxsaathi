"""Speech to text with Whisper on Groq. The API key stays here; recordings are never written to disk.

The browser sends the recording as the raw request body, held in memory only for as long as it takes
to turn it into text. TaxSaathi keeps neither the audio nor, until the person presses send, the text.
"""

import os
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from groq import Groq, RateLimitError
from starlette.concurrency import run_in_threadpool

from src.api.auth import limit, require_user
from src.retrieval.config import get_groq_api_key
from src.retrieval.languages import LANGUAGES, normalise

SPEECH_MODEL = os.getenv("GROQ_SPEECH_MODEL", "whisper-large-v3")
MAX_BYTES = 5 * 1024 * 1024  # far more than the 60 seconds the browser records
MIN_BYTES = 1000
AUDIO_TYPES = {"audio/webm": "webm", "audio/ogg": "ogg", "audio/mp4": "mp4", "audio/mpeg": "mp3", "audio/wav": "wav", "audio/x-wav": "wav"}
# Helps Whisper spell tax words. Only for English: an English hint can push other languages into English.
ENGLISH_HINT = "A question about Indian income tax: TDS, rebate, standard deduction, new tax regime, Union Budget, lakh."

router = APIRouter(prefix="/api", tags=["speech"])


def is_not_speech(segment: dict) -> bool:
    """Thresholds measured on silent recordings, where Whisper tends to invent words such as "Thank you"."""
    doubt, confidence = segment.get("no_speech_prob", 0), segment.get("avg_logprob", 0)
    return (doubt > 0.5 and confidence < -0.3) or (doubt > 0.2 and confidence < -1.0)


def spoken_text(result: Any) -> str:
    """The words heard, leaving out stretches Whisper itself believes are not speech."""
    segments = getattr(result, "segments", None)
    if segments:
        parts = (s if isinstance(s, dict) else s.model_dump() for s in segments)
        text = " ".join("".join(s["text"] for s in parts if not is_not_speech(s)).split())
    else:
        text = (result.text or "").strip()
    return text if any(c.isalnum() for c in text) else ""


def transcribe(audio: bytes, content_type: str, language: str) -> str:
    api_key = get_groq_api_key()
    if not api_key:
        raise HTTPException(status_code=503, detail="Voice input is not set up on this server.")
    options: dict[str, Any] = {}
    if language == "en":
        options["prompt"] = ENGLISH_HINT
    try:
        result = Groq(api_key=api_key).audio.transcriptions.create(
            file=(f"question.{AUDIO_TYPES[content_type]}", audio, content_type),
            model=SPEECH_MODEL,
            language=LANGUAGES[language][2],
            response_format="verbose_json",
            temperature=0,
            **options,
        )
    except RateLimitError:
        raise HTTPException(status_code=429, detail="Voice input is busy. Please try again in a minute.") from None
    except Exception as error:
        print(f"Transcription failed: {type(error).__name__}")  # no audio or text in the logs
        raise HTTPException(status_code=502, detail="The recording could not be turned into text. Please try again.") from None
    return spoken_text(result)[:1000]


@router.post("/transcribe")
async def transcribe_endpoint(
    request: Request, language: str = Query(default="en", max_length=8), user: dict = Depends(require_user)
) -> dict[str, str]:
    content_type = request.headers.get("content-type", "").split(";")[0].strip().lower()
    if content_type not in AUDIO_TYPES:
        raise HTTPException(status_code=415, detail="This audio format is not supported.")
    audio = bytearray()
    async for chunk in request.stream():
        audio += chunk
        if len(audio) > MAX_BYTES:
            raise HTTPException(status_code=413, detail="The recording is too long.")
    if len(audio) < MIN_BYTES:
        raise HTTPException(status_code=400, detail="The recording is empty.")
    limit(f"speech:{user['id']}", 40, 3600, "You have used voice input a lot this hour. Please type, or try later.")
    return {"text": await run_in_threadpool(transcribe, bytes(audio), content_type, normalise(language))}
