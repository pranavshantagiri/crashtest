"""Plain-English verdict: written by rules instantly, optionally improved by Claude.

The AI part is optional. It runs only if the `anthropic` package is installed and
credentials are available (`ant auth login` or ANTHROPIC_API_KEY). Any failure
falls back to the rule-based text, so the live demo never depends on it.
"""
import json
import logging
import os
from urllib.parse import urlsplit

from .grading import NAMES

log = logging.getLogger("crashtest")
MODEL = "claude-opus-5-5"


def display_name(url: str) -> str:
    parts = urlsplit(url)
    if parts.hostname in ("localhost", "127.0.0.1") and parts.path.startswith("/demo/"):
        return "The Snack Order demo" + (" (buggy)" if "bug=1" in parts.query else "")
    return parts.hostname or url


def rules(result: dict) -> str:
    host = display_name(result["url"])
    if result["grade"] == "?":
        return f"CrashTest couldn't inspect {host}: {result['issues'][0]['title'].lower()}."
    scores = result["scores"]
    best = max(scores, key=scores.get)
    worst = min(scores, key=scores.get)
    text = (f"{host} scored {result['overall']}/100, a grade {result['grade']}, across "
            f"{len(result['windows'])} real browsers. ")
    if scores[worst] >= 90:
        return text + "It held up well everywhere: no serious problems were found."
    text += f"Its strongest area is {NAMES[best].lower()} ({scores[best]}). "
    top = next((i for i in result["issues"] if i["category"] == worst), None)
    if top:
        text += f"The weakest is {NAMES[worst].lower()} ({scores[worst]}): {top['title'].lower()}."
    else:
        text += f"The weakest is {NAMES[worst].lower()} ({scores[worst]})."
    return text


def ai(result: dict) -> str | None:
    if os.environ.get("CRASHTEST_AI", "1") == "0":
        return None
    try:
        import anthropic
    except ImportError:
        return None
    brief = {
        "site": result["url"], "grade": result["grade"], "overall": result["overall"],
        "scores": {NAMES[k]: v for k, v in result["scores"].items()},
        "issues": [{k: i[k] for k in ("severity", "title", "detail", "where")} for i in result["issues"][:8]],
        "browsers": [w["label"] for w in result["windows"]],
    }
    try:
        client = anthropic.Anthropic(timeout=25.0, max_retries=1)
        response = client.beta.messages.create(
            model=MODEL,
            max_tokens=2000,
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            output_config={"effort": "low"},
            system=("You are a web quality engineer explaining an automated website test to a college "
                    "audience. Write exactly three short sentences of plain English, no markdown, no lists: "
                    "the overall verdict with the grade, the single biggest problem and who it affects, and "
                    "one concrete fix. Only use facts from the data."),
            messages=[{"role": "user", "content": json.dumps(brief)}],
        )
    except anthropic.AuthenticationError:
        log.info("AI summary skipped: no Anthropic credentials")
        return None
    except anthropic.APIConnectionError:
        log.info("AI summary skipped: no connection")
        return None
    except anthropic.APIStatusError as err:
        log.info("AI summary skipped: API error %s", err.status_code)
        return None
    except Exception as err:  # missing credentials raise before any request
        log.info("AI summary skipped: %s", err)
        return None
    if response.stop_reason == "refusal":
        return None
    text = " ".join(b.text for b in response.content if b.type == "text").strip()
    return text or None
