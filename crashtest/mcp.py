"""Lets a coding assistant (Claude Code, Codex, opencode, Cursor and others) use CrashTest: `crashtest mcp`.

This is the Model Context Protocol over standard input and output: one JSON message per line."""
import asyncio
import json
import sys

from . import __version__, export, safety, truth, truth_report
from .run import Options, Run

VERSIONS = ("2025-06-18", "2025-03-26", "2024-11-05")
URL = {"type": "string", "description": "Address of the page, for example http://localhost:3000"}
TOOLS = [
    {"name": "crash_test", "description": "Open a website in several real browsers, break things on purpose, and return a score and a list of problems with fixes. Takes one to three minutes. Only visits pages; submits nothing.",
     "inputSchema": {"type": "object", "properties": {"url": URL, "pages": {"type": "integer", "minimum": 1, "maximum": 25, "default": 1},
                                                      "quick": {"type": "boolean", "default": False, "description": "Skip the crash tests and the speed measurements"}}, "required": ["url"]}},
    {"name": "truth_test", "description": "Do one task on a website (such as placing an order), then repeat it under five failures and check whether the page tells the visitor the truth. "
     "THE TASK IS REALLY SUBMITTED ONCE, and earlier steps such as logging in are really repeated. Use it only on a site the user owns or a test copy, after the user has agreed.",
     "inputSchema": {"type": "object", "properties": {"url": URL, "steps": {"type": "array", "items": {"type": "string"}, "description": 'One step each: click "Add samosa" | type "22CS041" into "College roll number" | choose "Large" in "Size". The last one submits.'},
                                                      "user_agreed": {"type": "boolean", "description": "True only if the user said this is their site or a test copy, and that submitting once is fine"}}, "required": ["url", "steps", "user_agreed"]}},
]


async def call(name: str, a: dict) -> str:
    url = safety.normalise(str(a.get("url", "")))
    if name == "crash_test":
        quick = bool(a.get("quick"))
        run = Run(url, Options(pages=max(1, min(25, int(a.get("pages", 1)))), stress=not quick, speed=not quick))
        r = await run.execute()
        return (export.brief(r) if r["outcome"] == "graded" else f"Not graded. {r['reason']}") + f"\n\nFull report: {run.folder / 'report.html'}"
    if name == "truth_test":
        if a.get("user_agreed") is not True:
            raise ValueError("Ask the user first: the task is really submitted once, so it must be their own site or a test copy.")
        run = truth.Truth(url, truth.parse("\n".join(map(str, a.get("steps") or []))))
        return truth_report.brief(await run.execute()) + f"\n\nFull report: {run.folder / 'report.html'}"
    raise ValueError("There is no such tool.")


def reply(message: dict) -> dict | None:
    """The answer to one message, or None for a notification."""
    if not isinstance(message, dict) or "id" not in message or "method" not in message:
        return None
    method, params = message["method"], message.get("params") or {}
    out = {"jsonrpc": "2.0", "id": message["id"]}
    if method == "initialize":
        asked = params.get("protocolVersion")
        return out | {"result": {"protocolVersion": asked if asked in VERSIONS else VERSIONS[0], "capabilities": {"tools": {}}, "serverInfo": {"name": "crashtest", "version": __version__}}}
    if method == "ping":
        return out | {"result": {}}
    if method == "tools/list":
        return out | {"result": {"tools": TOOLS}}
    if method == "tools/call":
        try:
            text, bad = asyncio.run(call(params.get("name", ""), params.get("arguments") or {})), False
        except Exception as err:
            text, bad = (str(err).splitlines() or [type(err).__name__])[0], True
        return out | {"result": {"content": [{"type": "text", "text": text}], "isError": bad}}
    return out | {"error": {"code": -32601, "message": "Method not found"}}


def serve() -> int:
    answers, sys.stdout = sys.stdout, sys.stderr  # nothing else may write into the conversation
    for line in sys.stdin:
        if not line.strip():
            continue
        try:
            got = reply(json.loads(line))
        except ValueError:
            got = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}}
        if got:
            answers.write(json.dumps(got) + "\n")
            answers.flush()
    return 0
