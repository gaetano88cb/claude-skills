#!/usr/bin/env bash
# Stock goes down day by day, so the sample file has to be dated today.
set -eu
sed "s/__TODAY__/$(TZ=Europe/Rome date +%F)/g" "$(dirname "$0")/files/family-medications.json" > family-medications.json
