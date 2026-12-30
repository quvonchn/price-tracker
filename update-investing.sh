#!/bin/bash
# Reads the Investing.com prices and pushes them. The push rebuilds the site.
# Needs a clone of the repository with a Python environment in .venv.
set -euo pipefail
cd "$(dirname "$0")"
git pull --quiet --rebase --autostash
.venv/bin/python investing.py
git add docs/investing.json
git commit --quiet -m "Update Investing.com prices"
git push --quiet || { git pull --quiet --rebase && git push --quiet; }
