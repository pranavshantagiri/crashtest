"""Command line.

    crashtest                          open the app
    crashtest scan example.com         test a site from the terminal
    crashtest scan example.com --fail-on serious --sarif out.sarif     for CI
    crashtest truth demo:buggy         does the site tell the truth when something fails?
    crashtest mcp                      let a coding assistant use CrashTest
"""
import argparse
import asyncio
import json
import logging
import sys
import time
import urllib.request
import webbrowser
from pathlib import Path

from . import DEFAULT_PORT, __version__, ai, export, safety, server, truth, truth_report
from .rules import CATEGORIES, RANK
from .run import Options, Run


IDLE_LIMIT = 2 * 60 * 60  # seconds without anyone looking, after which the app closes itself


def already_open(port: int) -> bool:
    try:
        with urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{port}/api/about"), timeout=3) as r:
            return json.loads(r.read()).get("app") == "CrashTest"
    except (OSError, ValueError):
        return False


def open_app(port: int, show: bool) -> int:
    httpd = None
    for p in range(port, port + 10):
        try:
            httpd, app = server.serve(p)
            break
        except OSError:
            if already_open(p):
                print(f"CrashTest is already open at http://localhost:{p}")
                if show:
                    webbrowser.open(f"http://localhost:{p}")
                return 0  # otherwise another program uses this port: try the next
    if httpd is None:
        print(f"No free port between {port} and {port + 9}. Choose another with --port.")
        return 2
    address = f"http://localhost:{p}"
    print(f"CrashTest {__version__} is open at {address}\nPress Ctrl+C here, or Quit in the app, to stop.")
    if show:
        webbrowser.open(address)
    try:
        while not app.quit.wait(1):
            busy = app.current and app.current.state == "running"
            if not busy and time.monotonic() - app.last_seen > IDLE_LIMIT:
                break
    except KeyboardInterrupt:
        pass
    httpd.shutdown()
    return 0


def show(url: str, r: dict):
    print(f"\n{url}\nGrade {r['grade']}, {r['overall']}/100, {len(r['pages'])} page(s) in {r['seconds']:.0f} s")
    print("  " + "  ".join(f"{CATEGORIES[k][0]} {v}" for k, v in r["scores"].items()))
    if r["compare"]:
        print(f"  Since {r['compare']['when'][:10]}: {len(r['compare']['new'])} new, {len(r['compare']['fixed'])} fixed")
    for f in r["findings"][:20]:
        print(f"  {f['severity']:<9}{'' if f['sure'] else '(check) '}{f['title']}: {f['detail'][:110]}")


def tell(a) -> int:
    """0: honest every time. 1: it misled the visitor. 2: could not be tested."""
    demo = a.url in ("demo", "demo:buggy")
    if not demo and not a.mine:
        print("The task is really submitted once. Add --mine to confirm that this is your own site or a test copy.", file=sys.stderr)
        return 2
    if not ai.known(a.ai):
        print(f"Unknown AI: {a.ai}", file=sys.stderr)
        return 2
    httpd = None
    try:
        steps = truth.parse(a.steps.read_text(encoding="utf-8")) if a.steps else truth.DEMO if demo else None
        if demo:
            httpd, _ = server.serve(0)
            a.url = f"http://localhost:{httpd.server_address[1]}/demo/" + ("?bug=1" if a.url.endswith("buggy") else "")
        run = truth.Truth(safety.normalise(a.url), steps, a.ai, on_step=lambda t: print("  " + t, file=sys.stderr, flush=True))
        if steps is None:
            print("Do the task in the window that opens. When you see the confirmation, close that window.", file=sys.stderr)
        r = asyncio.run(run.execute())
    except Exception as err:
        print(f"CrashTest could not run: {(str(err).splitlines() or ['unknown error'])[0]}", file=sys.stderr)
        return 2
    finally:
        if httpd:
            httpd.shutdown()
    print(json.dumps(r, indent=1) if a.json else "\n" + truth_report.brief(r))
    print(f"Report: {run.folder / 'report.html'}", file=sys.stderr)
    return 1 if r["findings"] else 0


def main(argv=None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(prog="crashtest", description="Crash-test a website the way its visitors will.")
    parser.add_argument("--version", action="version", version=__version__)
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--no-open", action="store_true", help="don't open the app in a browser")
    sub = parser.add_subparsers(dest="command")
    s = sub.add_parser("scan", help="test one site and print the result")
    s.add_argument("url", help="address, or demo / demo:buggy for the built-in site")
    s.add_argument("--pages", type=int, default=3, help="how many pages of the site to test (default 3)")
    s.add_argument("--quick", action="store_true", help="skip the crash tests and the speed lab")
    s.add_argument("--no-speed", action="store_true")
    s.add_argument("--no-stress", action="store_true")
    s.add_argument("--fail-on", choices=RANK, help="exit with code 1 if a confirmed finding is this bad or worse")
    s.add_argument("--new-only", action="store_true", help="with --fail-on: ignore findings the previous run already had")
    s.add_argument("--sarif", type=Path)
    s.add_argument("--junit", type=Path)
    s.add_argument("--json", action="store_true", help="print the complete result as JSON")
    s.add_argument("--verbose", action="store_true")
    t = sub.add_parser("truth", help="do a task once, then see what the site says when it fails")
    t.add_argument("url", help="address, or demo / demo:buggy for the built-in shop")
    t.add_argument("--steps", type=Path, help="text file with one step per line; without it, a window opens and you do the task yourself")
    t.add_argument("--mine", action="store_true", help="confirm that this is your own site or a test copy: the task is really submitted once")
    t.add_argument("--ai", default="", metavar="NAME", help="let an AI read unclear messages: claude, codex, opencode, pi, or ollama:MODEL")
    t.add_argument("--json", action="store_true", help="print the complete result as JSON")
    sub.add_parser("mcp", help="let a coding assistant use CrashTest")
    a = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO if getattr(a, "verbose", False) else logging.WARNING, format="%(message)s")

    if a.command == "mcp":
        from . import mcp
        return mcp.serve()
    if a.command == "truth":
        return tell(a)
    if a.command != "scan":
        return open_app(a.port, not a.no_open)

    httpd = None
    if a.url in ("demo", "demo:buggy"):
        httpd, _ = server.serve(0)
        a.url = f"http://localhost:{httpd.server_address[1]}/demo/" + ("?bug=1" if a.url.endswith("buggy") else "")
    try:
        url = safety.normalise(a.url)
        options = Options(pages=max(1, a.pages), stress=not (a.quick or a.no_stress), speed=not (a.quick or a.no_speed))
        run = Run(url, options, on_step=lambda t: print("  " + t, file=sys.stderr, flush=True))
        r = asyncio.run(run.execute())
    except Exception as err:
        print(f"CrashTest could not run: {(str(err).splitlines() or ['unknown error'])[0]}", file=sys.stderr)
        return 2
    finally:
        if httpd:
            httpd.shutdown()

    if a.json:
        print(json.dumps(r, indent=1))
    if r["outcome"] != "graded":
        failing = []
        if not a.json:
            print(f"\n{url}\nNot graded. {r['reason']}")
    else:
        limit = RANK.index(a.fail_on) if a.fail_on else -1
        failing = [f for f in r["findings"] if f["sure"] and RANK.index(f["severity"]) <= limit and (f.get("new") or not (a.new_only and r["compare"]))]
        if not a.json:
            show(url, r)
    if a.sarif:
        a.sarif.write_text(export.sarif(r), encoding="utf-8")
    if a.junit:
        a.junit.write_text(export.junit(r, failing), encoding="utf-8")
    print(f"\nReport: {run.folder / 'report.html'}", file=sys.stderr if a.json else sys.stdout)
    return 2 if r["outcome"] != "graded" and a.fail_on else 1 if failing else 0


if __name__ == "__main__":
    sys.exit(main())
