#!/usr/bin/env bash
# Hold unsafe person locations, export, and check the export. deploy-data.sh runs this
# under the normalize lock, so normalize cannot change a location between the three steps.
# From the repo root: bash scripts/export-checked.sh
set -euo pipefail

# Hold flagged locations that are not clearly safe, so the export leaves them out. It only
# adds holds, and prints counts.
echo "→ Holding unsafe person locations..."
uv run --frozen privacy-holds mark

echo "→ Exporting the report data..."
bash scripts/generate_report.sh

# Nothing is uploaded unless every check passes. The checks print counts, never the text.
echo "→ Checking the export..."
uv run --frozen check-export data/export
