# Cloudflare Radar notebook

Install the project and notebook kernel with `uv sync --dev`. Copy `.env.example`
to `.env` and set `CLOUDFLARE_API_TOKEN` to a Cloudflare API token, or provide
both `CLOUDFLARE_API_EMAIL` and `CLOUDFLARE_API_KEY` for legacy authentication.

Start the local ClickHouse database with `docker compose up -d clickhouse`. Its
data is kept in the `clickhouse_data` Docker volume. The notebook appends each
ingestion run to historical snapshot, outage, bot-traffic, and raw-response
tables. Use `docker compose down` to stop ClickHouse; avoid `docker compose down
-v` if you want to keep the stored history.

Open `cloudflare_radar.ipynb` in VS Code and select the project's `.venv` Python
environment to fetch recent outages and bot traffic, then store a ClickHouse
snapshot. Ingestion requests up to 364 days from Radar and pages through all
outage results; older data already ingested remains available in ClickHouse.
For each outage-affected ASN, bot traffic is fetched in hourly, seven-day chunks
around each outage and stitched into the same snapshot.
Open `cloudflare_radar_analysis.ipynb` to select a stored snapshot, compare bot
traffic around outages, and visualize the results. Analysis reads from
ClickHouse and does not call the Radar API.
