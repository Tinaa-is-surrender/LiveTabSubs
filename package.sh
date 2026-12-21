#!/usr/bin/env bash
# The top folder name must not change: users update by copying over the old folder.
set -euo pipefail
name=$1
out=$(mktemp -d)
mkdir "$out/LiveTabSubs"
git archive HEAD install.bat uninstall.bat update.bat README.md README.ko.md LICENSE helper ':!helper/test_*.py' | tar -x -C "$out/LiveTabSubs"
cp -r extension/.output/chrome-mv3 "$out/LiveTabSubs/chrome-extension"
dest=$PWD/$name.zip
(cd "$out" && zip -qr "$dest" LiveTabSubs)
