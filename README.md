# CrashTest

**Break your website before your visitors do.**

CrashTest opens a website in real browsers as different visitors, checks what goes wrong, then breaks things on purpose to see what survives. You get one report with a score, proof for every problem, who it hurts and how to fix it.

**New: the [truth test](#truth-test).** You press *Place order* and the connection drops. Does the site tell you what really happened, or do you end up paying twice?

### [⬇ Download for Windows](https://github.com/pranavshantagiri/crashtest/releases/latest/download/CrashTest-Windows-Setup.exe) &nbsp;·&nbsp; [⬇ Download for Mac](https://github.com/pranavshantagiri/crashtest/releases/latest/download/CrashTest-Mac.zip)

Free, with no account and no Python needed. On Linux, use [this one line](#linux-or-a-terminal). It runs on your own computer and your reports stay there.

![The verdict: a score out of 100, seven areas and the first thing to fix](docs/verdict.png)

## Start in three steps

1. **Download** it with a link above and open the file.
2. **Get past the warning.** It appears because the app isn't signed with a paid certificate.
   - **Windows:** choose **More info**, then **Run anyway**.
   - **Mac:** move CrashTest to Applications and open it once. Then go to **System Settings, Privacy & Security** and choose **Open Anyway**.
3. **Type a website address** and press **Crash it**. No site at hand? Press **Try the broken demo shop**, which has ten planted bugs.

The report opens by itself after a minute or two.

![The start page](docs/home.png)

**You need** Windows 10 or 11, or a Mac with Apple silicon (M1 or newer). On Windows, the built-in Edge is enough. On a Mac, install Chrome. Firefox is tested too if you have it.

**To add an iPhone visitor**, press **Add an iPhone visitor** in the app. It downloads Safari's engine once.

**To close it**, press **Quit** in the app. Closing the tab leaves it running, and opening CrashTest again brings it back.

### Linux, or a terminal

You need Chrome. With [uv](https://docs.astral.sh/uv/getting-started/installation/), one line downloads and opens it:

```
uvx --from git+https://github.com/pranavshantagiri/crashtest crashtest
```

With Python 3.11 or newer:

```
pip install git+https://github.com/pranavshantagiri/crashtest
python -m crashtest
```

To add the iPhone visitor, use the button in the app, or on Linux run `python -m playwright install --with-deps webkit`.

<details>
<summary><b>Something isn't working</b></summary>

| Problem | Try this |
|---|---|
| Nothing opens | Go to `http://localhost:8787` in your browser |
| "No browser was found" | Install [Google Chrome](https://www.google.com/chrome/) and start again |
| The iPhone visitor can't be added | Your antivirus may have removed it. Everything else works without it |
| "Turned away by the site" | The site blocks automated visitors, so it can't be graded |
| `uvx` says "invalid peer certificate" or "Failed to resolve" | An antivirus or office network is checking your traffic. Use `uvx --native-tls --from …` |
| It is slow | Plug in your laptop, close heavy programs, or untick **Speed lab** |
| It still doesn't start | [Open an issue](https://github.com/pranavshantagiri/crashtest/issues) and attach `problem.log` from the `CrashTest` folder in your home folder, if it exists |
</details>

**More:** [A run, step by step](#a-run-step-by-step) · [The visitors](#the-visitors) · [What it checks](#what-it-checks) · [Crash tests](#crash-tests) · [Truth test](#truth-test) · [AI](#ai-if-you-want-it) · [Speed lab](#speed-lab) · [The report](#the-report) · [The score](#the-score) · [Avoiding false alarms](#avoiding-false-alarms) · [Command line](#command-line) · [CI](#in-ci) · [Under the hood](#under-the-hood) · [Limits](#what-it-cant-tell-you) · [Privacy](#privacy-and-safety)

## A run, step by step

1. **Visit.** Every visitor opens your first page at the same time, scrolls it, and reports what it saw.
2. **Explore.** CrashTest picks more pages (3 in total unless you choose otherwise). It takes one of each kind before a second of any, follows `robots.txt`, and avoids links such as log out, delete or add to cart.
3. **Confirm.** Suspicious differences are looked at again. Links are checked gently, 25 at most.
4. **Crash tests.** Things are broken on purpose, one at a time.
5. **Speed lab.** The page is loaded several times with nothing else running.
6. **Report.** Everything is scored, compared with your previous run and saved.

You can watch it happen:

![Five browsers testing the demo shop live](docs/live.png)

## The visitors

| Visitor | Browser | Screen | Used on |
|---|---|---|---|
| Laptop | Chrome | 1366 × 768 | every page |
| Android phone | Chrome, with touch and a phone's sharp screen | 412 × 839 | every page |
| Laptop | Firefox | 1366 × 768 | every page |
| iPhone | Safari's engine (WebKit) | 393 × 659 | every page, if installed |
| Laptop | Edge | 1366 × 768 | first page |
| Tablet | Chrome, with touch | 800 × 1208 | first page |

Chrome, Edge and Firefox are the real programs installed on your computer. If Chrome is missing, Edge stands in for it, because it uses the same engine. Each visit starts clean, with no cookies or saved files.

## What it checks

| Area | Problems it finds |
|---|---|
| **Works** | Pages that answer with an error, JavaScript errors, scripts, styles or data that fail to load, broken images, broken links |
| **Every device** | Sideways scrolling and the element causing it, pages not made for phones, tiny text, pages that are blank or laid out differently in one browser |
| **Accessible** | WCAG 2.0 to 2.2 rules, levels A and AA, from [axe-core](https://github.com/dequelabs/axe-core), on laptop and phone. Also zoom, dark mode and keyboard use |
| **Fast** | Slow main content, scripts that freeze the page, content that jumps around |
| **Survives failure** | Pages that fall apart when something else fails |
| **Easy to find** | Missing title, description, main heading or sharing preview, pages hidden from search engines |
| **Safe** | No encryption, code loaded over an unencrypted connection, missing protective headers |

## Crash tests

This is what most checkers don't do. Each test breaks one thing inside CrashTest's own browser. Your website is never attacked or changed.

| Test | How it is done | It fails when |
|---|---|---|
| **Every other domain goes down** | Blocks every request to other domains, then finds the one to blame | Over half of the text disappears |
| **Its own data requests fail** | Blocks the page's background requests to its own servers | Over half of the text disappears |
| **JavaScript never runs** | Turns JavaScript off | Over 80% of the text is missing |
| **Tiny screen or 400% zoom** | Uses a 320-pixel screen (WCAG 1.4.10) | The page scrolls sideways |
| **Translated into a longer language** | Makes every text about 40% longer | Text is cut off or the page gets too wide |
| **Visitor uses dark mode** | Asks the site for dark mode | More text becomes too faint to read |
| **Visitor has no mouse** | Presses Tab up to 40 times | Focus gets stuck, or often can't be seen |

A test that doesn't apply, such as dark mode on a site without one, is marked *Not tested*.

![Crash test results for the demo shop](docs/tests.png)

## Truth test

When something fails, does your site tell its visitor the truth?

1. Open **Truth test** in the app, press **Do the task**, and do it once in the window that opens: place an order, sign up, send a message.
2. CrashTest repeats the task under five failures.
3. It compares **what really happened** with **what the page said**. It knows what happened, because it caused the failure.

| Failure | A page that misleads |
|---|---|
| The connection drops before anything is sent | "Order placed!" |
| The server answers with an error | "Order placed!" |
| The server never answers | Nothing, or "Loading…" forever |
| It arrives, but the answer gets lost | "Failed, try again", so the visitor orders twice |
| The visitor presses the button twice | Two orders |

![The truth test on the demo shop: one honest answer out of five](docs/truth.png)

**Nothing is ordered twice.** Only your own first time reaches the server. In the repeats, the last step is caught inside CrashTest's browser and gets a copy of the first answer. Earlier steps, such as logging in or filling a cart, are really repeated.

**How it reads a page:** your first time shows what success looks like on your site, in any language. Clear English messages about failures are understood too. Anything else is marked *check by hand*. A page is only called misleading if it happens twice in a row.

**Use it only on your own site or a test copy.** What you type is not saved, but the report has pictures of the page. It can't do tasks with card forms from another company, file uploads or codes sent by text message.

From a terminal: `crashtest truth demo:buggy`, or `crashtest truth http://localhost:3000 --mine --steps order.txt` with one step per line:

```
click "Add samosa"
type "22CS041" into "College roll number"
click "Place order"
```

Without `--steps`, a window opens and you do the task yourself.

## AI, if you want it

CrashTest works without AI, and uses none unless you choose it. It is useful in two places.

**1. Let AI read messages the rules can't**, such as errors in other languages. Choose it in the truth test, or add `--ai NAME`:

| Name | What it uses | Tested |
|---|---|---|
| `ollama:MODEL` | A model on your own computer through [Ollama](https://ollama.com), offline | Yes, but the small model tried (0.6B) failed the exam below. Use a bigger one |
| `claude` | Claude Code | Yes |
| `opencode` | opencode, version 1 | It starts, but no answer was seen yet |
| `codex` | Codex, with your ChatGPT account | Not yet |
| `pi` | pi | Not yet |

They use the login you already have. The AI gets only the message on the page, has no tools (Codex has a read-only sandbox), and may answer with one word. Before it is used it must pass a **short exam** with known messages, one of which tries to trick it. If it fails, it isn't used, and the report says so.

**2. Let your coding assistant use CrashTest**, so it can test, fix and test again. This needs the terminal version. For Claude Code:

```
claude mcp add crashtest -- crashtest mcp
```

Any other assistant that supports MCP can run the command `crashtest mcp`. Assistants without MCP, such as pi, can run `crashtest scan URL --json`.

## Speed lab

Speed is measured last, one load at a time, because browsers sharing a computer slow each other down. Every load starts with an empty cache.

| Simulated visitor | Connection | Processor |
|---|---|---|
| Mid-range phone | Slow 4G | 4 times slower |
| Laptop | Broadband | Full speed |

It takes three loads, up to five if they disagree, and reports the middle result:

- **First content:** when anything appears.
- **Main content:** when the biggest thing on screen appears (LCP). Under 2.5 s is good.
- **Frozen by scripts:** how long taps and clicks are ignored.
- **Layout shift:** how much the page jumps (CLS). Under 0.1 is good.

## The report

Problems are listed worst first. Open one to see what is wrong, who it hurts, how to fix it, where it was seen, and a picture with the element outlined.

![One finding, opened: the layout breaks only in Edge](docs/finding.png)

- **Copy fix list** gives you all of it as text for a developer or a coding assistant.
- **Since last time** shows what is new and what is no longer found. Run the same address with the same settings again to see it.
- **What this report can't tell you** lists what wasn't tested in that run.

Every run is saved in its own folder:

| File | What it is |
|---|---|
| `report.html` | The whole report in one file, pictures included. Email it or archive it |
| `fix-brief.md` | The fix list |
| `result.json` | All the data, for your own tools |

## The score

| Works | Every device | Accessible | Fast | Survives failure | Easy to find | Safe |
|---|---|---|---|---|---|---|
| 25 | 20 | 20 | 15 | 10 | 5 | 5 |

Each area starts at 100 and drops with every finding:

- **Critical** costs most, then **serious**, **moderate** and **minor**.
- Each further problem costs a little less than the one before.
- A finding that is not fully confirmed costs half. One that affects only some of the tested pages costs less.
- **Fast** comes from the speed lab, using [Lighthouse's published scoring curves](https://developer.chrome.com/docs/lighthouse/performance/performance-scoring) without its Speed Index. Expect a similar number, not the same one.

Good averages can't hide a broken site: a confirmed critical problem caps the total at 59, and two serious ones in *Works* or *Every device* cap it at 74.

Grades: A+ from 95, A from 90, B from 80, C from 70, D from 60, and F below that.

## Avoiding false alarms

- A crash test must fail **twice in a row**.
- A browser difference must show up twice in that browser, and never between two visits with Chrome.
- If Edge and Firefox both disagree with Chrome in the same way, it is treated as timing. Edge uses Chrome's engine.
- A server that is slow, or that refuses programs, is not reported as a broken link.
- Anything still uncertain is labelled *check by hand*.

## Command line

This needs the terminal version, described under [Start](#start-in-three-steps). If `crashtest` isn't found, use `python -m crashtest`.

```
crashtest scan example.com
crashtest scan example.com --pages 10
crashtest scan demo:buggy
```

| Option | Meaning |
|---|---|
| `--pages 5` | How many pages to test. The default is 3 |
| `--quick` | Skip the crash tests and the speed lab |
| `--no-stress`, `--no-speed` | Skip just one of them |
| `--fail-on serious` | Exit with code 1 if a confirmed problem is this bad or worse |
| `--new-only` | With `--fail-on`, ignore problems the previous run already had |
| `--sarif FILE` | Save results for GitHub code scanning |
| `--junit FILE` | Save results for other CI systems |
| `--json` | Print the complete result, for other programs |

Exit codes: `0` nothing at that level, `1` something was found, `2` the site could not be tested.

## In CI

Test a preview of your site on every change:

```yaml
- uses: pranavshantagiri/crashtest@main
  with:
    url: https://staging.example.com
    pages: 5
    fail-on: serious
```

The report is attached to the workflow run.

## Under the hood

| File | Job |
|---|---|
| `crashtest/run.py` | Runs the steps in order, compares with the last run, saves the results |
| `crashtest/engine.py` | Starts the browsers and makes one visit |
| `crashtest/devices.py` | Describes the visitors |
| `crashtest/js/probe.js` | Runs inside the page and measures it without changing it |
| `crashtest/crawl.py`, `links.py` | Choose pages and check links |
| `crashtest/stress.py` | The crash tests |
| `crashtest/truth.py`, `js/recorder.js` | The truth test, and the part that watches you do the task |
| `crashtest/ai.py`, `mcp.py` | Optional AI: reading messages, and the connection for coding assistants |
| `crashtest/speed.py` | The speed lab |
| `crashtest/rules.py` | Turns measurements into findings and scores |
| `crashtest/evidence.py` | Cuts out and outlines the pictures |
| `crashtest/report.py`, `truth_report.py`, `export.py` | Write the reports and the CI files |
| `crashtest/server.py`, `web/` | The app |
| `crashtest/setup.py` | Finds your browsers and adds the iPhone visitor |
| `packaging/` | Builds the downloads |
| `crashtest/demo_site/` | The demo shop. Its planted bugs are explained in `bug.js` |

Built with [Playwright](https://playwright.dev), which drives every browser, axe-core (MPL 2.0) and Pillow. The app itself is plain HTML, CSS and JavaScript with nothing to build.

**Tests:** `pip install -e ".[dev]"`, then `pytest`. They use a small site full of known faults, where nearly every fault has a healthy twin, so false alarms fail the tests too.

## What it can't tell you

- Phones and tablets are simulated. Safari's engine is not Safari on a real iPhone.
- Automatic checks find only part of all accessibility problems. Have a person test too.
- The crash test doesn't log in, submit forms or pay. The truth test does only the task you show it.
- Nobody can see inside your server from a browser. "Could happen twice" means nothing in the request marks it as a repeat.
- Some sites turn automated browsers away. CrashTest reports that instead of a grade, and doesn't try to get around it.
- Speed depends on your computer. Plug in a laptop and close heavy programs first.

## Privacy and safety

- The app answers only your own computer, and other websites can't control it.
- Reports stay in the `CrashTest` folder in your home folder. If you run it from a copy of the code, they are in `runs`. Set `CRASHTEST_RUNS` to choose another place.
- Nothing is sent to an AI unless you choose one. Then it gets the message shown on the page, which can include what the page repeats, such as a name.
- Reports contain pictures of the pages you tested, so look before you share one.
- Test sites you own or have permission to test. A run makes a few dozen page visits.

## Where it came from

CrashTest began as a live demo for a presentation explaining Selenium: what it is, what it does and how to use it. That version is kept on the [`selenium-demo` branch](https://github.com/pranavshantagiri/crashtest/tree/selenium-demo). Version 2 is a complete rewrite.

## Licence

[MIT](LICENSE): free to use, change and share. The bundled axe-core keeps its own licence, [MPL 2.0](crashtest/js/vendor/axe-LICENSE.txt).
