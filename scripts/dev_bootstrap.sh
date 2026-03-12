#!/usr/bin/env bash
# Bootstrap a local development environment.
# Run once after cloning: bash scripts/dev_bootstrap.sh

set -euo pipefail

# Create venv if missing
if [ ! -d ".venv" ]; then
    echo "Creating .venv..."
    python3 -m venv .venv
fi

source .venv/bin/activate
pip install -U pip

# Install all deps from pyproject.toml (includes optional dev/llm groups)
pip install -e ".[dev,llm]"

# Copy .env.example if .env doesn't exist
if [ ! -f ".env" ]; then
    cp .env.example .env
    echo "Copied .env.example → .env — fill in your secrets."
fi

echo ""
echo "Dev environment ready. Next steps:"
echo "  1. Edit .env with your credentials"
echo "  2. Start Postgres (docker compose up -d  or  local pg)"
echo "  3. Run migrations: alembic upgrade head"
echo "  4. Start API:      uvicorn src.app.main:app --reload"
echo "  5. Start bot:      python -m src.telegram.bot"
echo "  6. Run tests:      pytest"
