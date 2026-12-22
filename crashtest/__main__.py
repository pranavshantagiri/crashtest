"""Command line.

    python -m crashtest                 start the dashboard (default)
    python -m crashtest scan URL        crash-test one site from the terminal
"""
import argparse
import logging
import sys
import time
import webbrowser

from . import DEFAULT_PORT, DEFAULT_WINDOWS, safety, server
from .profiles import select_profiles
from .scanner import Scan


def main(argv=None):
    parser = argparse.ArgumentParser(prog="crashtest", description="Crash-test websites in real browsers.")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--windows", type=int, default=DEFAULT_WINDOWS, help="browser windows per scan (1-9)")
    parser.add_argument("--headless", action="store_true", help="run browsers invisibly")
    parser.add_argument("--quick", action="store_true", help="skip the speed lab (faster, rougher speed score)")
    sub = parser.add_subparsers(dest="command")
    serve_p = sub.add_parser("serve", help="start the dashboard (default)")
    serve_p.add_argument("--no-browser", action="store_true", help="don't open the dashboard automatically")
    scan_p = sub.add_parser("scan", help="crash-test one URL and print the grade")
    scan_p.add_argument("url")
    args = parser.parse_args(argv)
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except AttributeError:
            pass
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)

    local = f"http://localhost:{args.port}"
    try:
        httpd, app = server.serve(args.port, args.windows, args.headless, args.quick)
    except OSError:
        if args.command != "scan":
            print(f"Port {args.port} is busy: is CrashTest already running? Try --port 8766.")
            return 1
        httpd = None  # the running dashboard already serves the demo site
    if args.command == "scan":
        url = args.url.replace("demo:bug", f"{local}/demo/?bug=1").replace("demo:fixed", f"{local}/demo/")
        url = safety.normalise(url)
        result = Scan(url, args.windows, args.headless, quick=args.quick).run()
        print(f"\n{result['url']}  →  grade {result['grade']}  ({result['overall']}/100)")
        for issue in result["issues"][:8]:
            print(f"  [{issue['severity']:>6}] {issue['title']}")
        print(f"\nReport: {local}/reports/{result['id']}/report.html  (while the dashboard runs)")
        print(f"File:   reports/{result['id']}/report.html")
        if httpd:
            httpd.shutdown()
        return 0

    names = ", ".join(p.label for p in select_profiles(args.windows))
    print(f"\n  CrashTest dashboard:  {local}")
    print(f"  Audience submit page: {app.lan_url}")
    print(f"  Browsers per scan:    {names}")
    print("\n  Press Ctrl+C to stop.\n")
    if not getattr(args, "no_browser", False):
        webbrowser.open(local)
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        httpd.shutdown()
    return 0


if __name__ == "__main__":
    sys.exit(main())
