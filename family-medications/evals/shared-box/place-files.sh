#!/usr/bin/env bash
set -eu
sed "s/__TODAY__/$(TZ=Europe/Rome date +%F)/g" "$(dirname "$0")/files/family-medications.json" > family-medications.json
