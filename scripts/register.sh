#!/usr/bin/env bash
#
# register.sh — example registration script for dotfi
#
# Called by the ScriptCatchProvider when a user runs /register in Telegram.
# Replace the placeholder commands below with your registrar's CLI tools or API calls.
#
# Usage: register.sh <account> <domain_sld>
#
# Contract:
#   On success: POST http://localhost:8000/api/caught       {"domain": "<sld>.fi"}
#   On failure: POST http://localhost:8000/api/caught/failed {"domain": "<sld>.fi"}

set -uo pipefail

ACCOUNT="${1:?Usage: register.sh account domain_sld}"
DOMAIN="${2:?}"
API="http://localhost:8000"

# TODO: Replace with your registrar's registration command.
echo "ERROR: register.sh is not configured. Edit this script to connect your registrar."
REGISTER_SUCCESS=false

if [ "${REGISTER_SUCCESS}" = "true" ]; then
    curl -s -X POST "${API}/api/caught" \
        -H "Content-Type: application/json" \
        -d "{\"domain\":\"${DOMAIN}.fi\"}" || true
else
    curl -s -X POST "${API}/api/caught/failed" \
        -H "Content-Type: application/json" \
        -d "{\"domain\":\"${DOMAIN}.fi\"}" || true
fi
