# Cloudflare Radar outage analysis

This repository collects Cloudflare Radar outage annotations and bot-traffic measurements for affected autonomous systems (ASNs).
The ingestion notebook saves each run to ClickHouse, and the analysis notebook compares traffic around those events.

## Setup

Use Python 3.14, [uv](https://docs.astral.sh/uv/), and Docker Compose.

```sh
uv sync --dev
cp .env.example .env
docker compose up -d clickhouse
```

For ingestion, set `CLOUDFLARE_API_TOKEN` in `.env`.
To authenticate with a legacy Global API Key, set both `CLOUDFLARE_API_EMAIL` and `CLOUDFLARE_API_KEY`.
The ClickHouse values in `.env.example` match the local Compose service.

Open a notebook in VS Code or another Jupyter editor and select `.venv` as the Python kernel.
Run its cells from top to bottom.

## Notebooks and modules

| File | Purpose |
| --- | --- |
| `cloudflare_radar.ipynb` | Fetches up to 364 days of outage annotations, pages through the results, queries hourly bot traffic in seven-day chunks around outages, and saves a snapshot to ClickHouse. |
| `cloudflare_radar_analysis.ipynb` | Loads a snapshot, compares mean bot traffic in the 24 hours before and after each outage, and plots traffic around outage periods. |
| `radar.py` | Sends Cloudflare Radar requests with token or legacy-key authentication, timeouts, and retries for rate limits and transient server errors. |
| `clickhouse_storage.py` | Creates the ClickHouse tables and reads or writes outage, traffic, comparison, and raw API-response data. |
| `radar_analysis.py` | Joins traffic measurements to outage events, calculates pre- and post-outage changes, and creates plots. |

The analysis notebook selects the newest stored snapshot by default.
Change `SNAPSHOT_ID` to inspect another snapshot from the list.
It reads from ClickHouse and needs no Cloudflare credentials.

## Stored data

ClickHouse stores data in the `clickhouse_data` Docker volume.
Each ingestion run writes snapshot metadata, outage events, bot-traffic points, and raw API responses.
The analysis notebook calculates pre- and post-outage deltas in memory and leaves the matching ClickHouse table unused.
`docker compose down` stops ClickHouse and preserves the volume.
`docker compose down -v` deletes it.

The `results/` directory contains saved reference exports.
`outages.csv` contains outage records, `bot_traffic.csv` contains time-series points, and `outage_bot_traffic.csv` joins traffic to outage windows.
`outage_bot_deltas.csv` records pre- and post-outage means, while `radar_raw.json` contains the API responses.

## Configuration

`compose.yaml` configures ClickHouse, `.env.example` lists the local credentials and connection values, and `pyproject.toml` declares the project dependencies.
