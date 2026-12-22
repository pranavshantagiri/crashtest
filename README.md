# CrashTest

**Break your website before your visitors do.**

CrashTest opens your site in real browsers as different visitors, then breaks things on purpose to see what survives. It gives you one report with proof, the people affected and the fix for every problem.

![A CrashTest report](docs/report.png)

## Start

You need Python 3.11 or newer, and Chrome. Edge and Firefox are used if you have them.

```
pip install .
crashtest
```

The app opens in your browser. Enter an address, or press **Try the broken demo shop**.

Safari's engine, for the iPhone visitor, is a separate download: `python -m playwright install webkit`.

## What it does

**Visits like people do.** Laptop, Android phone, tablet and iPhone, in Chrome, Edge, Firefox and Safari's engine. It picks a varied handful of pages, respects `robots.txt`, and skips links that could change something.

**Runs crash tests.** One failure at a time, all inside its own browser:

| Test | Question |
|---|---|
| Every other domain goes down | Does someone else's outage take your page with it, and whose? |
| Its own data requests fail | Is there still a page, or a blank screen? |
| JavaScript never runs | Is there anything to read? |
| Tiny screen or 400% zoom | Does it still fit? |
| Translated into a longer language | Is text cut off? |
| Visitor uses dark mode | Is it still readable? |
| Visitor has no mouse | Can you see where you are, and get out again? |

**Checks before it accuses.** A crash test must fail twice. A browser difference must appear twice in that browser and never between two Chrome visits. A slow or fussy server is not a broken link. What is still uncertain is marked, and costs half.

**Remembers.** Run it again and it shows what is new and what is gone.

## In CI

```yaml
- uses: pranavshantagiri/crashtest@v2
  with:
    url: https://staging.example.com
    fail-on: serious
```

Or anywhere else:

```
crashtest scan https://example.com --pages 5 --fail-on serious --new-only --sarif out.sarif --junit out.xml
```

Exit codes: `0` fine, `1` something at that level was found, `2` the site could not be tested.

## How the score works

Seven areas are weighted: works 25, every device 20, accessible 20, fast 15, survives failure 10, easy to find 5, safe 5. An area starts at 100 and drops with each finding, less so if the finding is uncertain or on few pages. Speed uses Lighthouse's published scoring curves without its Speed Index, so the number is close to Lighthouse's but not the same. A confirmed critical problem caps the total at 59, and two serious visible ones cap it at 74.

## What it can't tell you

- Phones are simulated. Safari's engine is not Safari on a real iPhone.
- Automatic accessibility checks find only part of the problems.
- It doesn't log in, submit forms or pay.
- Sites that turn automated browsers away are reported as such. CrashTest identifies itself honestly and doesn't try to get around them.

## Privacy

The app listens on your computer only. Reports stay in the `runs` folder and nothing is uploaded. Set `CRASHTEST_RUNS` to keep them elsewhere.

## Tests

`pip install -e ".[dev]"`, then `pytest`. The tests run against a small site of planted faults, each with a healthy twin to catch false alarms.

## Where it came from

CrashTest began as a live demo for a talk explaining Selenium. That version is on the [`main` branch history](https://github.com/pranavshantagiri/crashtest/commit/150e15a). Version 2 is a rewrite on [Playwright](https://playwright.dev), with accessibility checks by [axe-core](https://github.com/dequelabs/axe-core) (MPL 2.0).
