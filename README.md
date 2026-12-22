# CrashTest

**A live demo of what Selenium can do, built for a presentation that explains Selenium.**

We were asked to present Selenium, the tool that lets a program control a real web browser.
Slides alone make it sound abstract, so we built CrashTest. The audience names a website, and
Selenium opens it in several browsers at once, scrolls through it, looks for problems and gives
it a grade from A+ to F, all live on the projector.

It is a teaching project, not a commercial testing product. It works on any public website.

![The CrashTest dashboard after testing the buggy demo site](docs/dashboard.png)

## What is Selenium?

Selenium is a free, open-source tool for automating web browsers. Your code says "open this
page, click that button, read this text", and a real Chrome, Edge, Firefox or Safari does it.

```
your code  →  Selenium library  →  browser driver  →  real browser
(Python)      (WebDriver API)      (ChromeDriver…)     (Chrome…)
```

People mostly use it to test websites automatically: the same check can run in every browser,
after every change, without anyone clicking through the site by hand.

The smallest useful example:

```python
from selenium import webdriver
from selenium.webdriver.common.by import By

driver = webdriver.Chrome()                          # opens a real Chrome window
driver.get("https://www.wikipedia.org")              # goes to the page
print(driver.title)                                  # reads something
driver.find_element(By.NAME, "search").send_keys("Selenium\n")   # types and presses Enter
driver.quit()
```

### Selenium features to look for in this project

| Selenium idea | Where to see it |
|---|---|
| Starting and configuring browsers | [`crashtest/browser.py`](crashtest/browser.py) |
| Running several browsers in parallel | [`crashtest/scanner.py`](crashtest/scanner.py) |
| Running JavaScript inside the page | [`crashtest/probe.py`](crashtest/probe.py) and [`crashtest/js/`](crashtest/js) |
| Live events from the browser (WebDriver BiDi) | `add_javascript_error_handler` in [`crashtest/probe.py`](crashtest/probe.py) |
| Phone emulation, touch and slow networks (Chrome DevTools Protocol) | [`crashtest/browser.py`](crashtest/browser.py), [`crashtest/speed.py`](crashtest/speed.py) |
| Classic tests: find, click, type, wait, assert | [`tests/test_demo_site.py`](tests/test_demo_site.py) |

## Set it up

You need **Python 3.10 or newer** and **Google Chrome or Microsoft Edge**. The tiled windows
were built and tested on Windows.

```
git clone https://github.com/pranavshantagiri/crashtest.git
cd crashtest
pip install -r requirements.txt
```

Selenium downloads the matching browser drivers by itself the first time (this needs internet).

Two optional extras make the test cover more:

- **Firefox:** install it normally. CrashTest finds it.
- **Safari's engine (for iPhone and iPad):** `pip install playwright`, then
  `python -m playwright install webkit`. If your antivirus removes the program, CrashTest
  carries on without it.

## Use it

```
python -m crashtest
```

On Windows you can double-click `start.bat` instead. The dashboard opens at
<http://localhost:8765>.

1. Press **Buggy** next to *Demo* to test a small canteen site with bugs planted in it.
2. Press **Fixed** to test the same site without the bugs.
3. Paste any website address and press **Run test**.
4. Let the audience join in: the QR code opens a page where anyone on the same Wi-Fi can suggest
   a site. Nothing runs until the presenter approves it.

If phones can't open that page, allow Python through the Windows firewall on private networks.

| Command | What it does |
|---|---|
| `python -m crashtest scan wikipedia.org` | One test in the terminal |
| `python -m crashtest --windows 4` | Fewer windows, for a slower laptop |
| `python -m crashtest --quick` | Skips the speed lab: faster, with a rougher speed score |
| `python -m crashtest --headless` | Runs without showing the browser windows |

Every test saves a full report in `reports/<id>/report.html`.

## What it checks

| Category | Weight | What costs points |
|---|---|---|
| Mobile layout | 20% | Page wider than the phone, tiny text, tap targets under 24px, no viewport tag |
| Accessibility | 20% | WCAG 2 A/AA rule failures found by [axe-core](https://github.com/dequelabs/axe-core) |
| Speed | 15% | Main content slow to appear on a laptop or a phone, layout that jumps |
| Stability | 15% | JavaScript errors |
| Images & links | 15% | Images that don't load, links that lead nowhere (up to 25 checked) |
| Cross-browser | 10% | Edge or Firefox looking different from Chrome |
| Page basics | 5% | No title, description, main heading, language or HTTPS |

## How each device is simulated

A narrow desktop window is not a phone, so CrashTest recreates what a website can notice:

| Window | Engine | What is simulated |
|---|---|---|
| Laptop, wide screen | Chrome, Edge, Firefox | Exact page size, mouse and hover |
| Android phone, tablet | Chrome, Edge | Touch events, no hover, dense screen, mobile layout rules, Android identity |
| iPhone, iPad | WebKit, Safari's engine | The same, with Safari's engine and identity |

CrashTest opens the first six windows this computer supports. Firefox and WebKit run off screen at
full size, with a live picture in their tile.

**Speed is measured separately.** Browsers sharing a laptop slow each other down, so after the windows
close, the speed lab loads the page one at a time with an empty cache: as a laptop on broadband, and
as a mid-range phone on slow 4G. It reports the median of three loads, or five if they disagree.

**Failures are double-checked.** A slow server is not reported as a broken link, and an image that
failed in only one window is requested again before it counts.

### What it can't tell you

- Simulated phones are close, not identical. Safari's engine is not Safari itself, and real devices
  still matter for video, payments and performance.
- Automated accessibility checks find only some of the problems. A good score is not proof of compliance.
- It tests one page, without logging in or filling in forms.
- Some sites block automated browsers. CrashTest says so instead of guessing.
- Speed depends on your computer and connection. A hot or busy laptop gives slower numbers.

## Safety

Only the presenter's laptop can start tests or open reports. Phones can only suggest public
websites, never addresses on the local network, with at most three suggestions waiting each.

## Tests

```
python -m pytest
```

The suite runs fast checks, classic Selenium tests of the demo site, a check that every simulated
device looks right to a website, and two complete scans that must find every planted bug and pass
the clean site. The full scans take a few minutes. Skip them with
`python -m pytest --ignore=tests/test_scan.py`.

## Project layout

```
crashtest/    the program: browsers, checks, speed lab, grading, report, web server
web/          the dashboard and the audience's phone page
demo_site/    Snack Order, the demo site; the planted bugs are listed in bug.js
tests/        the pytest suite
```

An optional AI-written summary appears if the `anthropic` package has credentials. Set
`CRASHTEST_AI=0` to turn it off. Without it, a rule-based summary is shown.

## Credits

Built with [Selenium](https://www.selenium.dev), [axe-core](https://github.com/dequelabs/axe-core)
(bundled, MPL-2.0), [Pillow](https://python-pillow.org) and, optionally,
[Playwright](https://playwright.dev)'s WebKit build.
