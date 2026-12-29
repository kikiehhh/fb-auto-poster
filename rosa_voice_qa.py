"""Blind transcription and exact word checks for Rosa Shorts."""
import base64
import json
import re
import unicodedata
import urllib.error
import urllib.request


class VoiceQAError(RuntimeError):
    """A whole Short must be held if any one take cannot be verified."""


TRANSCRIPTION_MODELS = ("gemini-3.5-flash-lite", "gemini-3.8-flash")
_PROMPT = (
    "Transcribe the attached Indonesian audio verbatim. Return only the spoken "
    "words in their actual order. Do not translate, paraphrase, correct, infer "
    "missing words, or guess unclear syllables; use [tidak jelas] for unclear "
    "words. Keep repeated words, names, negations and the whole beginning/end. "
    "Write all numbers as the Indonesian words actually spoken, no digits."
)
_DIGITS = ("nol", "satu", "dua", "tiga", "empat", "lima", "enam", "tujuh", "delapan", "sembilan")


def _cardinal(n):
    if n < 10:
        return _DIGITS[n]
    if n == 10:
        return "sepuluh"
    if n == 11:
        return "sebelas"
    if n < 20:
        return _cardinal(n - 10) + " belas"
    for magnitude, word, one in ((10**12, "triliun", "satu triliun"), (10**9, "miliar", "satu miliar"),
                                 (10**6, "juta", "satu juta"), (1000, "ribu", "seribu"),
                                 (100, "ratus", "seratus"), (10, "puluh", "sepuluh")):
        if n >= magnitude:
            q, r = divmod(n, magnitude)
            head = one if q == 1 else _cardinal(q) + " " + word
            return head + (" " + _cardinal(r) if r else "")
    raise ValueError("invalid cardinal")


def _number(match):
    raw = match[0].replace(".", "")
    main, sep, decimal = raw.partition(",")
    if len(main) > 15:
        return match[0]  # ambiguous identifier: don't guess
    return _cardinal(int(main)) + (" koma " + " ".join(_DIGITS[int(i)] for i in decimal) if sep else "")


def tokens(text):
    text = unicodedata.normalize("NFC", text or "").casefold()
    text = re.sub(r"(?<=\d)\s*%", " persen", text)
    text = re.sub(r"(?<!\w)\d{1,3}(?:\.\d{3})+(?:,\d+)?(?!\w)|(?<!\w)\d+(?:,\d+)?(?!\w)", _number, text)
    text = re.sub(r"\b(km|kg|cm|mm)\b", lambda m: {
        "km":"kilometer", "kg":"kilogram", "cm":"sentimeter", "mm":"milimeter",
    }[m[0]], text)
    return re.findall(r"[^\W_]+", text, re.UNICODE)


def same_words(expected, heard):
    a, b = tokens(expected), tokens(heard)
    return bool(a) and a == b and not re.search(r"\[.*?\]", heard or "")


def transcribe(path, keys):
    if not keys:
        raise VoiceQAError("Rosa ASR unavailable: no Gemini key")
    wav = path.read_bytes()
    if len(wav) < 1000 or len(wav) > 8_000_000:
        raise VoiceQAError("Rosa ASR got empty or oversized sentence audio")
    prompt = {"contents": [{"role": "user", "parts": [{"text": _PROMPT},
               {"inline_data": {"mime_type": "audio/wav", "data": base64.b64encode(wav).decode("ascii")}}]}],
              "generationConfig": {"temperature": 0, "maxOutputTokens": 2048}}
    payload = json.dumps(prompt).encode()
    for model in TRANSCRIPTION_MODELS:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
        for key in keys:
            req = urllib.request.Request(url, data=payload, headers={"Content-Type":"application/json", "x-goog-api-key":key})
            try:
                with urllib.request.urlopen(req, timeout=20) as response:
                    value = json.loads(response.read())
                candidate = (value.get("candidates") or [{}])[0]
                if candidate.get("finishReason") != "STOP":
                    continue
                parts = candidate.get("content", {}).get("parts") or []
                transcript = " ".join(p["text"] for p in parts if isinstance(p.get("text"), str) and not p.get("thought")).strip()
                if transcript:
                    return transcript
            except (OSError, ValueError, TypeError, AttributeError, KeyError):
                continue
    raise VoiceQAError("Rosa ASR unavailable: no complete transcript")


def mismatch_summary(expected, heard):
    """Describe a failed exact-word gate without publishing unreleased words/audio."""
    a, b = tokens(expected), tokens(heard)
    first = next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b)))
    if not a:
        kind = "empty_expected"
    elif not b:
        kind = "empty_transcript"
    elif re.search(r"\[.*?\]", heard or ""):
        kind = "unclear_marker"
    elif len(a) != len(b):
        kind = "word_count_mismatch"
    else:
        kind = "word_substitution"
    return {"kind": kind, "expected_words": len(a), "heard_words": len(b),
            "matching_prefix_words": first}


def verify(path, expected, keys):
    heard = transcribe(path, keys)
    if not same_words(expected, heard):
        print("ROSA_ASR_DIAGNOSTIC " + json.dumps(mismatch_summary(expected, heard), sort_keys=True), flush=True)
        return False
    return True
