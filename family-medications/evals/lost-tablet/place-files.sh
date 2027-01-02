#!/usr/bin/env bash
# One dose at 00:00 each day, so yesterday's and today's are always past.
set -eu
sed "s/__YESTERDAY__/$(TZ=Europe/Rome date -d yesterday +%F)/g" "$(dirname "$0")/files/family-medications.json" > family-medications.json
