"""Talks to the Gemini API. The rest of the site does not know which AI answers."""

import json
import logging
import time
import urllib.error
import urllib.request

from django.conf import settings

from .content import BadAnswer, read_json
from .exceptions import Busy, KeyRefused, NoAnswer, NotConnected

logger = logging.getLogger(__name__)

URL = "https://generativelanguage.googleapis.com/v1beta/models"
TIMEOUT = 60
# After this many seconds no further model is tried.
PATIENCE = 45
JSON_ANSWER = {"responseMimeType": "application/json", "maxOutputTokens": 16384}


def is_connected():
    return bool(settings.GEMINI_API_KEY)


def ask(prompt, clean):
    """Returns clean(answer) and the model's name.

    Every model has its own free limit, so when one is busy the next one is tried.
    """
    if not is_connected():
        raise NotConnected
    problem = NoAnswer
    started = time.monotonic()
    for model in settings.GEMINI_MODELS:
        if time.monotonic() - started > PATIENCE:
            break
        try:
            return clean(read_json(_answer_text(_generate(model, prompt)))), model
        except BadAnswer as error:
            logger.warning("%s sent an unusable answer: %s", model, error)
        except urllib.error.HTTPError as error:
            reason = _reason(error)
            logger.warning("%s answered %s: %s", model, error.code, reason)
            if error.code in (401, 403) or "API key" in reason:
                raise KeyRefused from None
            if error.code == 429:
                problem = Busy
        except OSError as error:
            logger.warning("%s could not be reached: %s", model, type(error).__name__)
    raise problem


def available_models():
    """Names of the models that this key can use. For the command check_ai."""
    names = []
    for item in _request(f"{URL}?pageSize=1000").get("models", []):
        if "generateContent" in item.get("supportedGenerationMethods", []):
            names.append(item["name"].removeprefix("models/"))
    return names


def _generate(model, prompt):
    body = {"contents": [{"role": "user", "parts": [{"text": prompt}]}]}
    url = f"{URL}/{model}:generateContent"
    try:
        return _request(url, body | {"generationConfig": JSON_ANSWER})
    except urllib.error.HTTPError as error:
        # The prompt asks for JSON too, so a model that refuses these settings still works.
        if error.code != 400:
            raise
        reason = _reason(error)
        if "API key" in reason:
            raise KeyRefused from None
        logger.warning("%s refused the settings: %s", model, reason)
    return _request(url, body)


def _request(url, body=None):
    request = urllib.request.Request(
        url,
        data=None if body is None else json.dumps(body).encode(),
        headers={"Content-Type": "application/json", "x-goog-api-key": settings.GEMINI_API_KEY},
    )
    with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
        try:
            return json.load(response)
        except ValueError as error:
            raise BadAnswer("not JSON") from error


def _answer_text(data):
    try:
        parts = data["candidates"][0]["content"]["parts"]
        text = "".join(part.get("text", "") for part in parts if not part.get("thought"))
    except (KeyError, IndexError, TypeError, AttributeError) as error:
        raise BadAnswer("empty") from error
    return text


def _reason(error):
    try:
        return str(json.load(error)["error"]["message"])[:300]
    except (ValueError, KeyError, TypeError, OSError):
        return ""
