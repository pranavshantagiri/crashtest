"""Command line.

    crashtest                          open the app
    crashtest scan example.com         test a site from the terminal
    crashtest scan example.com --fail-on serious --sarif out.sarif     for CI
"""
import argparse
import asyncio
import logging
import sys
import time
import webbrowser
from pathlib import Path

from . import DEFAULT_PORT, __version__, export, safety, server
from .rules import CATEGORIES, RANK
from .run import Options, Run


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
    s.add_argument("--verbose", action="store_true")
    a = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO if getattr(a, "verbose", False) else logging.WARNING, format="%(message)s")

    if a.command != "scan":
        try:
            httpd, _ = server.serve(a.port)
        except OSError:
            print(f"Port {a.port} is busy. Is CrashTest already open? Otherwise try --port {a.port + 1}.")
            return 2
        address = f"http://localhost:{a.port}"
        print(f"CrashTest {__version__} is open at {address}\nPress Ctrl+C to stop.")
        if not a.no_open:
            webbrowser.open(address)
        try:
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            httpd.shutdown()
        return 0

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

    if r["outcome"] != "graded":
        failing = []
        print(f"\n{url}\nNot graded. {r['reason']}")
    else:
        limit = RANK.index(a.fail_on) if a.fail_on else -1
        failing = [f for f in r["findings"] if f["sure"] and RANK.index(f["severity"]) <= limit and (f.get("new") or not (a.new_only and r["compare"]))]
        print(f"\n{url}\nGrade {r['grade']}, {r['overall']}/100, {len(r['pages'])} page(s) in {r['seconds']:.0f} s")
        print("  " + "  ".join(f"{CATEGORIES[k][0]} {v}" for k, v in r["scores"].items()))
        if r["compare"]:
            print(f"  Since {r['compare']['when'][:10]}: {len(r['compare']['new'])} new, {len(r['compare']['fixed'])} fixed")
        for f in r["findings"][:20]:
            print(f"  {f['severity']:<9}{'' if f['sure'] else '(check) '}{f['title']}: {f['detail'][:110]}")
    if a.sarif:
        a.sarif.write_text(export.sarif(r), encoding="utf-8")
    if a.junit:
        a.junit.write_text(export.junit(r, failing), encoding="utf-8")
    print(f"\nReport: {run.folder / 'report.html'}")
    return 2 if r["outcome"] != "graded" and a.fail_on else 1 if failing else 0


if __name__ == "__main__":
    sys.exit(main())
