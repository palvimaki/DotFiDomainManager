#!/usr/bin/env bash
#
# catch.sh — example dropcatch script for dotfi
#
# Called by the ScriptCatchProvider when a user runs /catch in Telegram.
# Replace the placeholder commands below with your dropcatch service's CLI or API.
#
# Usage: catch.sh <account> <domain_sld>
#
# Contract:
#   On success: POST http://localhost:8000/api/caught       {"domain": "<sld>.fi"}
#   On failure: POST http://localhost:8000/api/caught/failed {"domain": "<sld>.fi"}

set -uo pipefail

ACCOUNT="${1:?Usage: catch.sh account domain_sld}"
DOMAIN="${2:?}"
API="http://localhost:8000"

# TODO: Replace with your dropcatch service's commands.
echo "ERROR: catch.sh is not configured. Edit this script to connect your dropcatch provider."
CATCH_SUCCESS=false

if [ "${CATCH_SUCCESS}" = "true" ]; then
    curl -s -X POST "${API}/api/caught" \
        -H "Content-Type: application/json" \
        -d "{\"domain\":\"${DOMAIN}.fi\"}" || true
else
    curl -s -X POST "${API}/api/caught/failed" \
        -H "Content-Type: application/json" \
        -d "{\"domain\":\"${DOMAIN}.fi\"}" || true
fi
