#!/bin/sh
# Downloads the latest CrashTest for Mac, checks it, puts it in your own Applications folder, and opens it.
set -eu
[ "$(uname -s)" = Darwin ] || { echo "This is for Mac. For Linux, see the README."; exit 1; }
[ "$(uname -m)" = arm64 ] || { echo "CrashTest for Mac needs Apple silicon (M1 or newer)."; exit 1; }
from=https://github.com/pranavshantagiri/crashtest/releases/download/v2.1.0/CrashTest-Mac.zip
folder=$(mktemp -d)
trap 'rm -rf "$folder"' EXIT
echo "Downloading CrashTest..."
curl -fsSL "$from" -o "$folder/CrashTest-Mac.zip"
curl -fsSL "$from.sha256" -o "$folder/CrashTest-Mac.zip.sha256"
(cd "$folder" && shasum -a 256 -c CrashTest-Mac.zip.sha256 >/dev/null) || { echo "The download is damaged. Nothing was installed. Please try again."; exit 1; }
ditto -x -k "$folder/CrashTest-Mac.zip" "$folder/app"
mkdir -p "$HOME/Applications"
rm -rf "$HOME/Applications/CrashTest.app"
mv "$folder/app/CrashTest.app" "$HOME/Applications/"
open "$HOME/Applications/CrashTest.app"
echo "Done. CrashTest is opening in your browser. Next time, open it from Applications in your home folder."
