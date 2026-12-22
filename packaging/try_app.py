"""Starts the finished app like a user would and runs the demo in it: python packaging/try_app.py PATH_TO_PROGRAM"""
import json
import subprocess
import sys
import time
import urllib.request

BASE = "http://localhost:8787"


def call(path, body=None):
    req = urllib.request.Request(BASE + path, json.dumps(body).encode() if body is not None else None, {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=10) as r:
        return r.read()


app = subprocess.Popen([sys.argv[1], "--no-open"])
try:
    for _ in range(60):
        try:
            about = json.loads(call("/api/about"))
            break
        except OSError:
            assert app.poll() is None, "the app closed by itself"
            time.sleep(1)
    print(about)
    assert b"Crash it" in call("/")
    call("/api/add-iphone", {})  # the button in the app
    end = time.time() + 300
    while (about := json.loads(call("/api/about")))["iphone"]["state"] == "working" and time.time() < end:
        time.sleep(2)
    assert about["browsers"]["webkit"], about
    call("/api/run", {"url": BASE + "/demo/?bug=1", "pages": 1, "speed": False})
    end = time.time() + 240
    while (live := json.loads(call("/api/live")))["state"] == "running" and time.time() < end:
        time.sleep(2)
    assert live["state"] == "done", live
    report = call(f"/runs/{live['id']}/report.html").decode()
    result = json.loads(call(f"/runs/{live['id']}/result.json"))
    print("Grade", result["grade"], result["overall"], "with", [v["label"] for v in result["pages"][0]["visits"]], "in", result["seconds"], "s")
    assert "webkit-iphone" in [v["device"] for v in result["pages"][0]["visits"] if v["state"] == "ok"], result["missing"]
    rules = {f["rule"] for f in result["findings"]}
    assert {"js-error", "broken-image", "too-wide", "stress-third_parties"} <= rules, rules
    assert "data:image/webp" in report
    call("/api/truth", {"url": BASE + "/demo/?bug=1", "demo": True, "mine": True})
    end = time.time() + 240
    while (live := json.loads(call("/api/live")))["state"] == "running" and time.time() < end:
        time.sleep(2)
    assert live["state"] == "done", live
    told = {t["id"]: t["title"] for t in json.loads(call(f"/runs/{live['id']}/result.json"))["tests"]}
    print("Truth test", told)
    assert told["error"] == "False success" and told["offline"] == "Honest" and told["twice"] == "Could happen twice", told
    assert "data:image/webp" in call(f"/runs/{live['id']}/report.html").decode()
    call("/api/quit", {})
    app.wait(20)
    print("The packaged app works and quits cleanly.")
finally:
    if app.poll() is None:
        app.kill()
