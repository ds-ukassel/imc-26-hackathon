# Cloudflare Radar notebook

Install the project and notebook kernel with `uv sync --dev`. Copy `.env.example`
to `.env` and set `CLOUDFLARE_API_TOKEN` to a Cloudflare API token, or provide
both `CLOUDFLARE_API_EMAIL` and `CLOUDFLARE_API_KEY` for legacy authentication.

Open `cloudflare_radar.ipynb` in VS Code and select the project's `.venv` Python
environment. The notebook fetches the last 7 days of outage annotations and then
queries bot request categories for each ASN found in those outages.
