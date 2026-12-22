![CrashTest: break your website before your visitors do](https://raw.githubusercontent.com/pranavshantagiri/crashtest/main/docs/banner-light.png)

A completely redesigned report that shows much more, a new look, and an easier install. See it on the [website](https://pranavshantagiri.github.io/crashtest/) or open the [sample report](https://pranavshantagiri.github.io/crashtest/sample.html).

## Download

- **Windows 10 or 11:** `CrashTest-Windows-Setup.exe`
- **Mac with Apple silicon (M1 or newer):** `CrashTest-Mac.zip`

Open it (on Windows it installs and opens by itself), then press **Try the broken demo shop**. Python isn't needed. You need Chrome or Edge, and Firefox is used too if you have it.

**The first time, your computer will warn you.** The app isn't signed with a paid certificate, so Windows and macOS don't recognise the publisher.

- **Windows:** choose **More info**, then **Run anyway**.
- **Mac:** move CrashTest to Applications and open it once. Then go to **System Settings, Privacy & Security** and choose **Open Anyway**.

Only do this for a file from this page. You can compare it with its `.sha256` file, and see [how it was built](https://github.com/pranavshantagiri/crashtest/actions/workflows/release.yml) from the public code.

## What's new in 2.2

**A film of your page loading.** See what a visitor on a slow phone looks at, second by second.

![A film strip of a page loading](https://raw.githubusercontent.com/pranavshantagiri/crashtest/main/docs/speed.webp)

**Where your points went,** and roughly how many each fix is worth.

![The top of a report](https://raw.githubusercontent.com/pranavshantagiri/crashtest/main/docs/verdict.webp)

**Much more in the report:** what the page downloads, which other companies it contacts, which cookies it sets, how it looks in search and when shared, a safety checklist, problems per page, and what held up.

**Easier to install.** The Windows installer has no pages to click through, and there is a one-line install for Windows and Mac.

**Fixed:** with some antivirus programs, a report sometimes never finished loading.
