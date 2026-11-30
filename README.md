# Cloudflare Radar outage analysis

This project collects Cloudflare Radar outage annotations and bot traffic for affected autonomous systems (ASNs). The notebooks store each collection run in ClickHouse and compare bot traffic before, during, and after reported outages.

## Setup

The project requires Python 3.14, [uv](https://docs.astral.sh/uv/), and Docker Compose.

```sh
uv sync --dev
cp .env.example .env
docker compose up -d clickhouse
```

Set `CLOUDFLARE_API_TOKEN` in `.env` before running the ingestion notebook. A legacy Global API Key can be used by setting both `CLOUDFLARE_API_EMAIL` and `CLOUDFLARE_API_KEY` instead. The ClickHouse connection settings in `.env.example` match the local Compose service and can be changed when needed.

Open a notebook in VS Code or another Jupyter editor and select the project's `.venv` Python environment as its kernel. Run the cells from top to bottom.

## Notebooks and modules

| File | Purpose |
| --- | --- |
| `cloudflare_radar.ipynb` | Fetches up to 364 days of outage annotations, pages through the results, fetches hourly bot-traffic data in seven-day chunks around outages for affected ASNs, and saves a snapshot in ClickHouse. |
| `cloudflare_radar_analysis.ipynb` | Loads a stored snapshot, compares mean bot traffic in the 24 hours before and after each outage, and plots traffic signals around outage periods. |
| `radar.py` | Cloudflare Radar API client with token or legacy-key authentication, request timeouts, and retries for rate limits and transient server errors. |
| `clickhouse_storage.py` | Creates the ClickHouse tables and reads or writes outage, traffic, comparison, and raw API-response data. |
| `radar_analysis.py` | Joins traffic measurements to outage events, calculates pre- and post-outage changes, and creates the notebook plots. |

The analysis notebook uses the newest stored snapshot by default. Set `SNAPSHOT_ID` to another ID from the snapshot list to inspect an earlier run. Analysis only reads from ClickHouse and does not need Cloudflare credentials.

## Stored data

ClickHouse keeps snapshots in the `clickhouse_data` Docker volume. Each ingestion run stores snapshot metadata, outage events, bot-traffic points, and raw API responses. The schema also includes a table for pre- and post-outage deltas. Stopping the service with `docker compose down` preserves the volume; `docker compose down -v` removes it.

The files in `results/` are existing exports for reference. `outages.csv` contains outage records, `bot_traffic.csv` contains time-series points, `outage_bot_traffic.csv` joins traffic to outage windows, `outage_bot_deltas.csv` records pre- and post-outage means, and `radar_raw.json` preserves API responses.

## Repository layout

`cloudflare_radar.ipynb` and `cloudflare_radar_analysis.ipynb` contain the ingestion and analysis workflows. The Python modules hold the reusable API, storage, and analysis code, while `compose.yaml`, `.env.example`, and `pyproject.toml` define the local database, configuration, and Python dependencies.
