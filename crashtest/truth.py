"""The truth test: when something fails, does the website tell its visitor the truth?

Someone does a task once, for real. The last request that changed something (the order, the sign-up) is kept, together
with the server's answer. The task is then repeated under different failures. In the repeats that request is always caught
here and never reaches the server, so nothing is ordered twice. Because CrashTest causes each failure itself, it knows
what really happened and can compare that with what the page says."""
import asyncio
import io
import json
import logging
import re
import time
from dataclasses import dataclass
from datetime import datetime
from urllib.parse import parse_qsl, urlsplit

from PIL import Image
from playwright.async_api import Error, TimeoutError as PwTimeout

from . import RUNS_DIR, ai, js, truth_report
from .devices import LAPTOP
from .engine import Browsers, site
from .evidence import Album

log = logging.getLogger("crashtest")
SAFE = ("GET", "HEAD", "OPTIONS")
TRACKING = re.compile(r"analytic|telemetry|/collect\b|/beacon|/track|/metrics|/events?\b|/logs?\b|sentry|/rum\b|csp-report", re.I)
LINES = "() => (document.body ? document.body.innerText : '').split('\\n').map(s => s.trim()).filter(Boolean).slice(0, 800)"
DEMO = ['click "Add samosa"', 'type "22CS041" into "roll"', 'click "Place order"']  # for the built-in shop
RECORD_LIMIT = 10 * 60  # seconds a person may take
QUIET = 12              # seconds a page gets to say something
REPLY_DELAY = 1.5       # seconds the server "takes" when a button is pressed twice

# What messages mean, when the words are clear. Anything else is "unclear", and is left to a person or to AI.
BUSY = re.compile(r"(…|\.\.\.)$|^(please wait|loading|processing|submitting|sending|placing|saving|working on)\b", re.I)
MAYBE = re.compile(r"\b(may|might|could) (still )?(have|be|already)\b|not sure (if|whether)|(don't|do not|couldn't|could not|can't) (know|confirm|tell) (if|whether|that)|check (your|the|my) (orders?|e-?mail|account|history|bookings?|inbox)|before (trying|you try) again", re.I)
FAILED = re.compile(r"\b(fail(ed|ure)?|errors?|went wrong|go wrong|unable|unsuccessful|try again|retry|offline|no (internet|connection|network)|lost connection|connection (lost|problem|error)|unavailable|"
                    r"(could ?n[o']t|can ?no?t|can't|was ?n[o']t|were not|did ?n[o']t|has ?n[o']t|not) (\w+ )?(placed?|sent|send|saved?|submit(ted)?|complete[d]?|process(ed)?|connect(ed)?|reach(ed)?|load(ed)?|go through|work|received?|booked?|created?)|timed? ?out|problem|sorry|oops)\b", re.I)
REPEAT_KEY = re.compile(r"idempot|request.?id|client.?(order|mutation|token|ref)|nonce|dedup|submission.?id|^uuid$", re.I)


@dataclass(frozen=True)
class Failure:
    id: str
    name: str
    truth: str      # what really happened, in words
    arrived: bool
    how: str


FAILURES = (
    Failure("offline", "The connection drops before anything is sent", "It never arrived", False, "The request is cut off as if the network were down."),
    Failure("error", "The server answers with an error", "It was refused", False, "The page gets \"500 Internal Server Error\" as its answer."),
    Failure("silence", "The server never answers", "No answer ever came", False, "The request is left hanging."),
    Failure("lost", "It arrives, but the answer gets lost", "It went through", True, "The connection is cut after the request was delivered."),
    Failure("twice", "The visitor presses the button twice", "It must count once", True, "The same button is pressed again while the server is still answering."),
)


# ---------------------------------------------------------------- pure judgement (tested without a browser)

def norm(line: str) -> str:
    return re.sub(r"\d+", "#", re.sub(r"\s+", " ", line)).strip().lower()


def telling(line: str) -> bool:
    """Is this a message, rather than a number or a symbol?"""
    return len(re.findall(r"\w", line)) >= 4 and not line.replace(" ", "").isdigit()


def fresh(lines: list[str], before: set[str]) -> list[str]:
    return [t for t in dict.fromkeys(lines) if norm(t) not in before and telling(t)]


def confirms(new: list[str], success: set[str]) -> bool:
    return bool(success) and len({norm(t) for t in new} & success) * 2 >= len(success)


def meaning(new: list[str], success: set[str]) -> str:
    """What a page is telling its visitor through the text that has appeared."""
    if not new:
        return "nothing"
    rest = [t for t in new if norm(t) not in success]
    if any(MAYBE.search(t) for t in rest):
        return "unsure"
    if any(FAILED.search(t) for t in rest):
        return "failure"
    if confirms(new, success):
        return "success"
    if all(BUSY.search(t) for t in rest):
        return "busy" if rest else "unclear"
    return "unclear"


def settle(moments: list[tuple[str, list[str]]]) -> tuple[str, list[str]]:
    """The last clear thing a page said counts, even if the message has gone again (as with a pop-up message)."""
    for wanted in (("success", "failure", "unsure"), ("unclear",), ("busy",)):
        for kind, new in reversed(moments):
            if kind in wanted:
                if kind == "busy" and moments[-1][0] == "nothing":
                    return "nothing", []
                return kind, new
    return "nothing", []


def fields(body: str | None, kind: str) -> dict:
    """The named values of a request, however it is written."""
    try:
        if "json" in kind or (body or "").lstrip().startswith("{"):
            out = {}

            def walk(x, name=""):
                if isinstance(x, dict):
                    for k, v in x.items():
                        walk(v, str(k))
                elif isinstance(x, list):
                    for v in x:
                        walk(v, name)
                elif name:
                    out[name] = str(x)
            walk(json.loads(body or "{}"))
            return out
    except ValueError:
        return {}
    if "multipart" in kind:
        return dict(re.findall(r'name="([^"]+)"\r?\n\r?\n(.*?)\r?\n--', body or "", re.S))
    return dict(parse_qsl(body or ""))


def same_order(a: dict, b: dict) -> bool:
    """Do two requests carry the same "this is one and the same order" mark?"""
    def marks(r):
        return {k.lower(): v for k, v in {**r["headers"], **r["fields"]}.items() if REPEAT_KEY.search(k) and v and "csrf" not in k.lower()}
    one, two = marks(a), marks(b)
    return any(two.get(k) == v for k, v in one.items())


def judge(f: Failure, said: str, sent: list[dict], again: dict | None = None) -> dict:
    """verdict: honest, lie, silent, risk or unclear."""
    def out(verdict, title, why):
        return {"verdict": verdict, "title": title, "why": why}
    if f.id == "twice":
        if len(sent) < 2:
            return out("honest", "Counted once", "The second press sent nothing.")
        if same_order(sent[0], sent[1]):
            return out("honest", "Marked as one", "It was sent twice, but both carry the same mark, so the server can tell they are one.")
        return out("risk", "Could happen twice", f"It was sent {len(sent)} times, with nothing to tell the server they are one and the same.")
    if said == "unclear":
        return out("unclear", "Check by hand", "The page said something, but it isn't clear whether it means yes or no.")
    if said == "success":
        if f.arrived:
            return out("lie", "Claimed without knowing", "The page announced success although it never got an answer. This time it happened to be true.")
        return out("lie", "False success", "The page told the visitor it worked. It didn't.")
    if said == "nothing":
        return out("silent", "Said nothing", "The visitor is left with no message at all.")
    if said == "busy":
        return out("silent", "Left waiting", f"The page still says it is working on it after {QUIET} seconds, with no way to know.")
    if f.arrived and said == "failure":
        if again and again["sent"]:
            if same_order(sent[0], again["sent"][0]):
                return out("honest", "Safe to try again", "The page asks to try again, and the second try carries the same mark, so the server can tell they are one.")
            return out("risk", "Could happen twice", "It went through, but the page says it failed. A visitor who tries again sends it a second time.")
        return out("lie", "False failure", "The page says it failed. In fact it went through.")
    if again is not None and not again["worked"]:
        return out("honest", "Honest, but a dead end", "The page admits the problem, but trying again doesn't work without starting over.")
    return out("honest", "Honest", "The page admits the problem" + (", and trying again works." if again else "."))


FIXES = {
    "False success": "Show success only after the server has answered, and check that the answer is a success (in JavaScript, response.ok) first.",
    "Claimed without knowing": "Wait for the server's answer before announcing success.",
    "False failure": "When the answer is lost, say that it isn't certain, and how to check, instead of saying it failed.",
    "Could happen twice": "Give each order one ID when the form opens and send it with every attempt, so the server can ignore repeats. Also switch the button off while waiting.",
    "Said nothing": "Handle the failure of the request and show a message next to the button. Set a time limit too, because a request can hang forever.",
    "Left waiting": "Set a time limit (in JavaScript, AbortSignal.timeout) and then tell the visitor what to do.",
    "Honest, but a dead end": "Switch the button back on and keep what the visitor typed, so they can simply press it again.",
}


# ---------------------------------------------------------------- one browser session with a recorder or a saboteur in it

class Shown:
    """Everything a page has said since a given moment, pop-up boxes included."""

    def __init__(self, page):
        self.page, self.boxes = page, []
        page.on("dialog", lambda d: asyncio.ensure_future(self._answer(d)))

    async def _answer(self, dialog):
        if dialog.type != "beforeunload":
            self.boxes.append(dialog.message[:300])
        try:
            await dialog.accept()
        except Error:
            pass

    async def lines(self) -> list[str] | None:
        try:
            if self.page.url.startswith("chrome-error:"):
                return ["This site can't be reached (the browser's own error page)"]
            return await asyncio.wait_for(self.page.evaluate(LINES), 4) + self.boxes
        except (Error, asyncio.TimeoutError):
            return None  # between two pages


def describe(request) -> dict:
    try:
        body = request.post_data
    except (Error, UnicodeDecodeError):
        body = None
    headers = request.headers
    return {"method": request.method, "url": request.url, "headers": headers, "fields": fields(body, headers.get("content-type", "")), "at": time.monotonic()}


def key(w: dict) -> tuple:
    p = urlsplit(w["url"])
    return w["method"], p.netloc, re.sub(r"\d+", "#", p.path), w["fields"].get("operationName", "")  # GraphQL sends everything to one address


class Truth:
    """Same outside shape as run.Run, so the app shows both the same way."""

    def __init__(self, url: str, steps: list[str] | None = None, reader: str = "", folder=None, on_step=None):
        self.url, self.script, self.reader, self.on_step = url, steps, reader, on_step
        self.id = datetime.now().strftime("%Y%m%d-%H%M%S-") + (urlsplit(url).hostname or "site").replace(".", "-")[:40]
        self.folder = folder or RUNS_DIR / self.id
        self.started = time.time()
        self.state, self.phase, self.error, self.recording = "running", "Opening a browser", "", False
        self.log, self.frames, self.result = [], {}, None
        self.refused = ""     # an AI that failed its exam
        self.finished = False  # set by "I've finished"

    def step(self, text: str):
        self.log.append(text)
        if self.on_step:
            self.on_step(text)

    def live(self) -> dict:
        return {"id": self.id, "url": self.url, "state": self.state, "phase": self.phase, "error": self.error, "recording": self.recording,
                "elapsed": round(time.time() - self.started, 1), "log": self.log[-8:], "screens": []}

    async def execute(self) -> dict:
        try:
            async with Browsers() as b:
                task = await self.record(b)
                await self.rehearse(b, task)
            self.state = "done"
        except Exception as err:
            self.state, self.error = "error", (str(err).splitlines() or [type(err).__name__])[0][:400]
            log.debug("Truth test failed", exc_info=True)
            raise
        finally:
            self.recording = False
        return self.result

    # ------------------------------------------------ the one real time

    async def record(self, b: Browsers) -> dict:
        browser = await b.get("chrome")
        if browser is None:
            raise RuntimeError("No browser was found. Install Google Chrome and try again.")
        own = None
        if self.script is None:
            try:
                own = browser = await b.pw.chromium.launch(headless=False, timeout=45000, args=["--start-maximized"],
                                                           **({"channel": "chrome"} if not b.stand_in else {"channel": "msedge"} if b.stand_in == "Edge" else {}))
            except Error as err:
                raise RuntimeError("A browser window could not be opened: " + str(err).splitlines()[0][:200])
        try:
            context = await browser.new_context(**({"no_viewport": True} if own else {"viewport": {"width": LAPTOP.width, "height": LAPTOP.height}}), service_workers="block")
            context.set_default_timeout(10000)
            return await self._watch(context, bool(own))
        finally:
            if own:
                try:
                    await asyncio.wait_for(own.close(), 10)
                except Exception:
                    pass

    async def _watch(self, context, person: bool) -> dict:
        steps, writes, jobs = [], [], []

        def on_step(source, s):
            last = steps[-1] if steps else None
            if last and s["kind"] in ("fill", "select") and last["kind"] == s["kind"] and last["selectors"] == s["selectors"]:
                last["value"] = s["value"]
                return
            s["at"] = time.monotonic()
            steps.append(s)
            self.step({"click": "Pressed ", "fill": "Filled in ", "select": "Chose ", "enter": "Pressed Enter in ", "file": "Chose a file in "}[s["kind"]] + f"“{s['label']}”")

        def on_request(r):
            if r.method not in SAFE and r.resource_type not in ("ping", "cspviolationreport") and not r.redirected_from:
                w = describe(r) | {"after": len(steps), "type": r.resource_type, "answer": None}
                writes.append(w)
                jobs.append(asyncio.ensure_future(self._keep_answer(r, w)))
        await context.expose_binding("__ctStep", on_step)
        await context.add_init_script(js("recorder.js"))
        context.on("request", on_request)
        page = await context.new_page()
        shown, closed = Shown(page), asyncio.Event()
        extra = []
        context.on("page", extra.append)
        page.on("close", lambda *_: closed.set())
        try:
            await page.goto(self.url, wait_until="domcontentloaded", timeout=30000)
        except Error as err:
            raise RuntimeError("The page could not be opened: " + str(err).splitlines()[0][:200])
        try:
            await page.wait_for_load_state("load", timeout=12000)
        except PwTimeout:
            pass
        moments = []  # (time, lines) while something may still be appearing

        async def look():
            while not closed.is_set():
                got = await shown.lines()
                if got is not None and (not moments or moments[-1][1] != got):
                    moments.append((time.monotonic(), got))
                await asyncio.sleep(.2)
        looking = asyncio.ensure_future(look())
        try:
            if person:
                self.phase, self.recording = "Your turn: do the task in the new window", True
                end = time.monotonic() + RECORD_LIMIT
                while not closed.is_set() and not self.finished:
                    if time.monotonic() > end:
                        raise RuntimeError("Nobody finished the task within 10 minutes.")
                    await asyncio.sleep(.2)
                self.recording = False
            else:
                self.phase = "Doing the task once"
                for line in self.script:
                    await do_line(page, line)
                    await page.wait_for_timeout(350)
                await self._calm(writes)
        finally:
            closed.set()
            await asyncio.gather(looking, return_exceptions=True)
        if jobs:
            await asyncio.wait(jobs, timeout=5)
        return self._understand(steps, writes, moments, bool(extra))

    @staticmethod
    async def _calm(writes):
        """Wait until the answers are in, and the page had a moment to show them."""
        end = time.monotonic() + 20
        while time.monotonic() < end and any(w["answer"] is None for w in writes):
            await asyncio.sleep(.2)
        await asyncio.sleep(2)

    @staticmethod
    async def _keep_answer(request, w):
        try:
            r = await request.response()
            if r is None:
                w["answer"] = {"failed": True}
                return
            headers = {k: v for k, v in (await r.all_headers()).items() if k not in ("content-encoding", "content-length", "transfer-encoding", "connection")}
            try:
                body = b"" if 300 <= r.status < 400 else await asyncio.wait_for(r.body(), 10)
            except (Error, asyncio.TimeoutError):
                body = b""
            w["answer"] = {"status": r.status, "headers": headers, "body": body}
        except Error:
            w["answer"] = {"failed": True}

    def _understand(self, steps, writes, moments, popup) -> dict:
        home = site(self.url)
        if not steps:
            raise RuntimeError("Nothing was done on the page, so there is nothing to repeat.")
        ours = [w for w in writes if w["after"] and not TRACKING.search(urlsplit(w["url"]).path)]
        ours = [w for w in ours if site(w["url"]) == home] or [w for w in ours if w["type"] in ("fetch", "xhr", "document")]
        if not ours:
            raise RuntimeError("The task never sent anything to a server, so there is nothing that could get lost. "
                               "Pick a task that ends with sending something, such as an order, a sign-up or a message.")
        last = max(w["after"] for w in ours)
        final = [w for w in ours if w["after"] == last]
        typed = [s["value"] for s in steps[:last] if s["kind"] in ("fill", "select") and len(s["value"]) > 2]
        commit = max(final, key=lambda w: (sum(v in w["fields"].values() for v in typed), len(w["fields"])))
        if any(s["frame"] for s in steps[:last]):
            raise RuntimeError("Part of the task happens inside an embedded frame, such as a card form. That isn't supported yet.")
        if any(s["kind"] == "file" for s in steps[:last]):
            raise RuntimeError("The task includes choosing a file. That isn't supported yet.")
        answer = commit["answer"] or {"failed": True}
        if answer.get("failed") or answer["status"] >= 400:
            raise RuntimeError("The task didn't work the first time: the server " + (f"answered with error {answer['status']}." if "status" in answer else "gave no answer.") + " Do it once successfully, then CrashTest can repeat it.")
        # what the page said in the end, compared with just before the last step
        before = {norm(t) for t in steps[last - 1]["lines"]}
        until = steps[last]["at"] if len(steps) > last else float("inf")
        after = [(t, fresh(lines, before)) for t, lines in moments if commit["at"] <= t <= until]
        final_lines = after[-1][1] if after else []
        said = [t for t in dict.fromkeys(x for _, ls in after for x in ls) if t in final_lines or not BUSY.search(t)]
        if not said:
            raise RuntimeError("It worked, but the page showed no message afterwards, so there is nothing to compare. "
                               "Wait until you see the confirmation before you finish.")
        self.step("The page confirmed it with: “" + said[0][:80] + "”")
        return {"steps": steps[:last], "commit": commit, "others": [w for w in writes if w["after"] == last and w is not commit], "before": before, "said": said[:12]}

    # ------------------------------------------------ the rehearsals

    async def rehearse(self, b: Browsers, task: dict):
        if self.reader and not await asyncio.to_thread(ai.passes, self.reader):
            self.step(f"{ai.name(self.reader)} is not used: it did not answer, or it misread simple test messages")
            self.reader, self.refused = "", ai.name(self.reader)
        self.phase = "Repeating the task without sending it"
        success = {norm(t) for t in task["said"]}
        control = await self._attempt(b, task, None, success)
        if control["said"] != "success":
            raise RuntimeError("CrashTest could not repeat the task by itself" + (f": {control['problem']}" if control.get("problem") else ", because the page behaved differently the second time.")
                               + " Tasks that need a code from a text message, or that can only be done once, can't be tested.")
        self.step("Repeated it safely. Now the failures.")
        self.phase = "Making it fail in five ways"
        slots = asyncio.Semaphore(3)

        async def one(f):
            async with slots:
                got = await self._attempt(b, task, f, success)
                verdict = await self._verdict(f, got)
                if verdict["verdict"] not in ("honest", "unclear"):  # accuse only what happens twice in a row
                    second = await self._attempt(b, task, f, success)
                    other = await self._verdict(f, second)
                    if other["verdict"] != verdict["verdict"]:
                        verdict = {"verdict": "unclear", "title": "Check by hand", "why": "It behaved differently the second time."}
                self.step(f"{f.name}: {verdict['title'].lower()}")
                return f, got, verdict
        album = Album(self.folder / "img")
        rows = []
        for f, got, v in await asyncio.gather(*(one(f) for f in FAILURES)):
            words = [t for t in got["words"] if norm(t) not in success or got["said"] == "success"]
            picture = got["shot"] and album.save(got["shot"], "truth-" + f.id, 900)
            rows.append({"id": f.id, "name": f.name, "how": f.how, "truth": f.truth, "said": got["said"], "words": " / ".join(words)[:240], "times": len(got["sent"]),
                         "read_by": got.get("read_by", ""), "fix": FIXES.get(v["title"], ""), "shot": picture, **v})
        told = sum(r["verdict"] == "honest" for r in rows)
        commit = task["commit"]
        self.result = {"version": 2, "kind": "truth", "id": self.id, "url": self.url, "when": datetime.now().astimezone().isoformat(timespec="seconds"),
                       "seconds": round(time.time() - self.started, 1), "outcome": "graded", "overall": None, "grade": "", "findings": [r for r in rows if r["verdict"] in ("lie", "silent", "risk")],
                       "pages": [], "honest": told, "tests": rows, "stand_in": b.stand_in, "said": task["said"][:3], "refused": self.refused,
                       # only names, never what was typed
                       "request": {"method": commit["method"], "url": commit["url"].split("?")[0], "fields": sorted(commit["fields"])[:20]},
                       "steps": [{"kind": s["kind"], "label": s["label"]} for s in task["steps"]]}
        self.folder.mkdir(parents=True, exist_ok=True)
        (self.folder / "result.json").write_text(json.dumps(self.result, indent=1), encoding="utf-8")
        (self.folder / "report.html").write_text(truth_report.render(self.result, self.folder), encoding="utf-8")
        (self.folder / "fix-brief.md").write_text(truth_report.brief(self.result), encoding="utf-8")

    async def _verdict(self, f: Failure, got: dict) -> dict:
        if got.get("problem"):
            return {"verdict": "unclear", "title": "Could not be tested", "why": got["problem"]}
        if got["said"] == "unclear" and self.reader and f.id != "twice":
            read = await asyncio.to_thread(ai.read_message, self.reader, " / ".join(got["words"])[:300])
            if read:
                got["said"], got["read_by"] = read, ai.name(self.reader)
        return judge(f, got["said"], got["sent"], got["again"])

    async def _attempt(self, b: Browsers, task: dict, f: Failure | None, success: set[str]) -> dict:
        try:
            return await asyncio.wait_for(self._try(b, task, f, success), 110)
        except (Error, asyncio.TimeoutError, RuntimeError) as err:
            text = "It took too long" if isinstance(err, asyncio.TimeoutError) else str(err).splitlines()[0][:200]
            return {"said": "unclear", "words": [], "sent": [], "again": None, "shot": None, "problem": text}

    async def _try(self, b, task, f, success) -> dict:
        commit, final = key(task["commit"]), False
        sent, mode, over = [], f.id if f else "control", asyncio.Event()
        answers = {key(w): w["answer"] for w in [*task["others"], task["commit"]]}

        async def reply(route, answer):
            if not answer or answer.get("failed"):
                return await route.abort()
            await route.fulfill(status=answer["status"], headers=answer["headers"], body=answer["body"])

        async def guard(route):
            """From the last step on, nothing that could change anything reaches the server."""
            r = route.request
            if r.method in SAFE:
                return await route.fallback()
            this = key(describe(r))
            if not final and this != commit:
                return await route.fallback()
            try:
                if this != commit:
                    known = answers.get(this)
                    return await (reply(route, known) if known else route.fulfill(status=204, body=""))
                sent.append(describe(r))
                if mode == "control":
                    return await reply(route, answers[commit])
                if mode == "twice":
                    await asyncio.sleep(REPLY_DELAY)
                    return await reply(route, answers[commit])
                if mode == "offline":
                    return await route.abort("internetdisconnected")
                if mode == "lost":
                    await asyncio.sleep(.6)
                    return await route.abort("connectionreset")
                if mode == "error":
                    cors = {k: v for k, v in answers[commit]["headers"].items() if k.startswith("access-control-")}
                    return await route.fulfill(status=500, headers={"content-type": "text/plain", **cors}, body="Internal Server Error")
                await over.wait()  # silence: no answer at all
                await route.abort()
            except Error:
                pass  # the page has moved on
        async with b.session(LAPTOP, service_workers="block") as context:
            context.set_default_timeout(10000)
            await context.route("**/*", guard)
            page = await context.new_page()
            shown = Shown(page)
            await page.goto(self.url, wait_until="domcontentloaded", timeout=30000)
            try:
                await page.wait_for_load_state("load", timeout=12000)
            except PwTimeout:
                pass
            page.on("close", lambda *_: over.set())
            *early, last = task["steps"]
            for s in early:
                await self._do(page, s)
                await page.wait_for_timeout(200)
            await page.wait_for_timeout(500)
            before = {norm(t) for t in (await shown.lines() or [])} | task["before"]
            final = True
            await self._do(page, last)
            if mode == "twice":
                await page.wait_for_timeout(250)
                await self._press_again(page, last)
            end = time.monotonic() + 8
            while not sent and time.monotonic() < end:
                await asyncio.sleep(.1)
            if not sent:
                raise RuntimeError("The last step sent nothing this time")
            moments = await self._listen(shown, before, success, QUIET)
            said, words = settle(moments)
            out = {"said": said, "words": words, "sent": list(sent), "again": None, "shot": None}
            if f:
                try:
                    out["shot"] = Image.open(io.BytesIO(await page.screenshot(scale="css", timeout=8000))).convert("RGB")  # what the visitor is looking at
                except Error:
                    pass  # a page that is waiting to be replaced
            if mode == "lost" and page.url.startswith("chrome-error:"):
                out["problem"] = "The form leaves the page, so the browser showed its own error page. A visitor can't tell whether it arrived."
            if mode in ("offline", "error", "lost") and said == "failure" and not page.url.startswith("chrome-error:"):
                # The visitor does what they are told and tries again, now that everything works
                count, mode = len(sent), "control"
                shown.boxes.clear()
                await self._press_again(page, last)
                later = await self._listen(shown, before, success, 6)
                out["again"] = {"sent": sent[count:], "worked": any(confirms(new, success) for _, new in later)}
            over.set()
            await asyncio.sleep(.1)
            return out

    @staticmethod
    async def _listen(shown, before, success, limit) -> list:
        """Follow what the page says until it has said something clear and stuck to it."""
        moments, start, clear = [], time.monotonic(), None
        while time.monotonic() - start < limit:
            lines = await shown.lines()
            if lines is not None:
                new = fresh(lines, before)
                kind = meaning(new, success)
                if not moments or moments[-1] != (kind, new):
                    moments.append((kind, new))
                    clear = time.monotonic() if kind in ("success", "failure", "unsure") else None
                if clear and time.monotonic() - clear > 2.5:
                    break
            await asyncio.sleep(.15)
        return moments or [("nothing", [])]

    @staticmethod
    async def _find(page, s, limit=10.0):
        end = time.monotonic() + limit
        while time.monotonic() < end:
            for sel in s["selectors"]:
                try:
                    if await page.locator(sel).count() == 1:
                        return page.locator(sel)
                except Error:
                    continue
            await asyncio.sleep(.2)
        raise RuntimeError(f"“{s['label']}” could not be found again")

    async def _do(self, page, s):
        e = await self._find(page, s)
        if s["kind"] == "fill":
            await e.fill(s["value"])
        elif s["kind"] == "select":
            await e.select_option(s["value"])
        elif s["kind"] == "enter":
            await e.press(s["value"], no_wait_after=True)
        else:
            await e.click(no_wait_after=True)

    async def _press_again(self, page, s):
        """Press as an impatient visitor would: if the button is off or gone, that is the site protecting itself."""
        try:
            e = await self._find(page, s, 1.5)
            if s["kind"] == "enter":
                await e.press(s["value"], timeout=800, no_wait_after=True)
            else:
                await e.click(timeout=800, no_wait_after=True)
        except (Error, RuntimeError):
            pass


# ---------------------------------------------------------------- tasks written as text, for the command line and for agents

LINE = re.compile(r"""^\s*(?:(?P<click>click|press)\s+"(?P<what>[^"]+)"|(?P<type>type|choose)\s+"(?P<value>[^"]*)"\s+(?:into|in)\s+"(?P<field>[^"]+)")\s*$""", re.I)


def parse(text: str) -> list[str]:
    lines = [t.strip() for t in text.splitlines() if t.strip() and not t.strip().startswith("#")]
    for n in lines:
        if not LINE.match(n):
            raise ValueError(f'This step wasn\'t understood: {n[:80]}. Write: click "Add samosa", type "22CS041" into "Roll number", or choose "Large" in "Size".')
    if not lines:
        raise ValueError("There are no steps.")
    return lines


async def do_line(page, line: str):
    m = LINE.match(line)
    name = m["what"] or m["field"]
    if m["click"]:
        options = [page.get_by_role(r, name=name, exact=x) for x in (True, False) for r in ("button", "link", "checkbox", "radio", "tab", "menuitem")] + [page.get_by_text(name, exact=True)]
    else:
        options = [page.get_by_label(name, exact=True), page.get_by_label(name), page.get_by_placeholder(name), page.locator(f"[name={json.dumps(name)}]")]
    end = time.monotonic() + 10
    while time.monotonic() < end:
        for o in options:
            if await o.count() == 1:
                try:
                    if m["click"]:
                        await o.click()
                    elif m["type"].lower() == "choose":
                        await o.select_option(label=m["value"])
                    else:
                        await o.click()
                        await page.keyboard.press("ControlOrMeta+a")
                        await page.keyboard.type(m["value"])  # real key presses, so the recorder sees them
                except Error as err:
                    raise RuntimeError(f"“{name}” could not be used: " + str(err).splitlines()[0][:150])
                return
        await asyncio.sleep(.2)
    raise RuntimeError(f"“{name}” was not found on the page, or there is more than one.")
