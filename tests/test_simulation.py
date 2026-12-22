"""Each simulated device must look like the real thing to a website."""
import pytest

from crashtest import browser
from crashtest.profiles import ALL_PROFILES, browser_installed

SIGNALS = """return {
  width: document.documentElement.clientWidth, height: innerHeight, dpr: devicePixelRatio,
  finger: matchMedia('(pointer: coarse)').matches, hover: matchMedia('(hover: hover)').matches,
  ua: navigator.userAgent}"""


@pytest.mark.parametrize("profile", ALL_PROFILES, ids=lambda p: p.id)
def test_website_sees_the_right_device(profile, base_url):
    if not browser_installed(profile.browser):
        pytest.skip(f"{profile.browser} is not installed")
    driver = browser.start(profile, None, headless=True)
    try:
        driver.get(base_url + "/demo/")
        seen = driver.execute_script(SIGNALS)
        assert (seen["width"], seen["height"]) == (profile.width, profile.height)
        assert seen["finger"] == profile.handheld
        assert seen["hover"] != profile.handheld
        if profile.handheld:
            assert seen["dpr"] == pytest.approx(profile.dpr, abs=0.01)
            assert ("iPhone" in seen["ua"] or "iPad" in seen["ua"]) if profile.browser == "webkit" \
                else "Android" in seen["ua"]
        if profile.chromium and profile.handheld:
            browser.swipe_up(driver, profile)
            assert driver.execute_async_script(
                "var done = arguments[0]; setTimeout(function () { done(scrollY > 50); }, 500)")
    finally:
        driver.quit()
