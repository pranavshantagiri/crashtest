"""Fast checks that don't open a browser."""
import pytest

from crashtest import grading, links, safety, speed
from crashtest.profiles import ALL_PROFILES, layout


@pytest.mark.parametrize("raw, expected", [
    ("example.com", "https://example.com"),
    ("http://example.com/a?b=1", "http://example.com/a?b=1"),
    ("localhost:8765/demo/", "https://localhost:8765/demo/"),
])
def test_normalise_accepts_websites(raw, expected):
    assert safety.normalise(raw) == expected


@pytest.mark.parametrize("raw", ["", "javascript:alert(1)", "file:///C:/secret.txt", "notawebsite",
                                 "https://user:pw@example.com"])
def test_normalise_rejects_bad_input(raw):
    with pytest.raises(safety.UnsafeUrl):
        safety.normalise(raw)


@pytest.mark.parametrize("raw", ["http://localhost:8765", "http://127.0.0.1/", "http://192.168.1.1/",
                                 "http://10.0.0.5/", "http://169.254.169.254/latest/meta-data"])
def test_audience_cannot_target_private_addresses(raw):
    with pytest.raises(safety.UnsafeUrl):
        safety.check_public(raw)


def test_letter_grades():
    assert [grading.letter(s) for s in (100, 92, 85, 75, 65, 30)] == ["A+", "A", "B", "C", "D", "F"]


def test_layout_fits_every_window_on_screen(monkeypatch):
    monkeypatch.setattr("crashtest.profiles.work_area", lambda: (0, 0, 1920, 1200))
    profiles = ALL_PROFILES[:6]
    placed = layout(profiles)
    assert set(placed) == {p.id for p in profiles}
    for p in profiles:
        pl = placed[p.id]
        assert pl.x + pl.w <= 1920 and pl.y + pl.h <= 1200
        assert p.width * pl.scale <= pl.w and p.height * pl.scale <= pl.h


def _window(**extra):
    base = {"status": "ok", "kind": "desktop", "label": "Chrome · Laptop", "id": "c",
            "perf": {"load": 800, "requests": 5, "bytes": 1000},
            "meta": {"title": "t", "description": "d", "h1": 1, "lang": "en", "viewport": True, "https": True},
            "images": {"broken": []}, "jsErrors": [], "a11y": []}
    base.update(extra)
    return base


def test_clean_page_gets_top_grade():
    result = grading.grade([_window()], {"pairs": [], "max": None})
    assert result["grade"] == "A+" and result["issues"] == []


def test_javascript_error_is_reported_and_costs_points():
    result = grading.grade([_window(jsErrors=["ReferenceError: x is not defined"])], {"pairs": [], "max": None})
    assert result["scores"]["stability"] < 70
    assert result["issues"][0]["title"] == "JavaScript error"


def test_every_browser_blocked_gives_unknown_grade():
    result = grading.grade([{"status": "blocked", "label": "Chrome · Laptop"}], {})
    assert result["grade"] == "?"


# ---------------------------------------------------------------- results you can trust

def _lab(desktop, phone, cls=0):
    return [{"id": i, "label": i, "lcp": v, "cls": cls, "load": v} for i, v in (("desktop", desktop), ("phone", phone))]


def test_engines_wording_the_same_error_differently_count_once():
    chrome = _window(jsErrors=["Uncaught ReferenceError: x is not defined"])
    safari = _window(label="Safari engine · iPhone", jsErrors=["Can't find variable: x"])
    result = grading.grade([chrome, safari], {"max": None})
    assert result["scores"]["stability"] == 60
    assert [i["where"] for i in result["issues"]] == [["Chrome · Laptop", "Safari engine · iPhone"]]


def test_speed_score_uses_the_speed_lab():
    assert grading.grade([_window()], {"max": None}, _lab(900, 1800))["scores"]["speed"] == 100
    slow = grading.grade([_window()], {"max": None}, _lab(900, 7000))
    assert slow["scores"]["speed"] == 60 and "7.0 s" in slow["issues"][0]["title"]


def test_page_that_never_shows_content_does_not_crash_the_grading():
    assert grading.grade([_window()], {"max": None}, _lab(None, None))["scores"]["speed"] == 20


def test_page_that_jumps_around_is_reported():
    titles = [i["title"] for i in grading.grade([_window()], {"max": None}, _lab(900, 900, cls=0.3))["issues"]]
    assert titles == ["Page jumps around while loading"]


def test_speed_lab_repeats_when_runs_disagree():
    assert speed._disagree([{"lcp": 1000}, {"lcp": 1900}])
    assert not speed._disagree([{"lcp": 1000}, {"lcp": 1100}])


def test_slow_server_is_not_reported_as_a_broken_link(monkeypatch):
    monkeypatch.setattr(links, "_try", lambda url: None)
    monkeypatch.setattr(links.time, "sleep", lambda s: None)
    found = [{"url": "http://localhost/a", "text": "A", "sameOrigin": True}]
    result = links.check(found, "http://localhost/")
    assert result["broken"] == [] and result["unverified"] == 1


@pytest.mark.parametrize("status, kept", [(200, 0), (404, 1)])
def test_image_that_failed_in_one_window_is_double_checked(monkeypatch, status, kept):
    monkeypatch.setattr(links, "_status", lambda url: status)
    src = "http://localhost/a.png"
    windows = [_window(images={"broken": [src]}, issueCount=1), _window(images={"broken": []}, issueCount=0)]
    links.drop_flaky_images(windows, "http://localhost/")
    assert len(windows[0]["images"]["broken"]) == kept == windows[0]["issueCount"]
