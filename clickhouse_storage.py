import json
import os
from datetime import datetime, timezone
from uuid import uuid4
from typing import Any, cast

import clickhouse_connect
import pandas as pd


class ClickHouseStore:
    def __init__(self, client: Any) -> None:
        self.client = client

    @classmethod
    def from_env(cls) -> "ClickHouseStore":
        client = clickhouse_connect.get_client(
            host=os.getenv("CLICKHOUSE_HOST", "127.0.0.1"),
            port=int(os.getenv("CLICKHOUSE_PORT", "8123")),
            username=os.getenv("CLICKHOUSE_USER", "radar"),
            password=os.getenv("CLICKHOUSE_PASSWORD", "radar-local"),
            database=os.getenv("CLICKHOUSE_DB", "radar"),
        )
        try:
            if not client.ping():
                raise RuntimeError("ClickHouse did not respond to ping")
        except Exception as error:
            raise RuntimeError(
                "Cannot reach local ClickHouse. Start it with `docker compose up -d clickhouse`."
            ) from error
        return cls(client)

    def ensure_schema(self) -> None:
        statements = [
            """CREATE TABLE IF NOT EXISTS radar_snapshots (
                snapshot_id String,
                collected_at DateTime64(3, 'UTC'),
                date_range String,
                outage_rows UInt32,
                bot_asns UInt32,
                bot_points UInt32,
                delta_rows UInt32
            ) ENGINE = MergeTree
            PARTITION BY toYYYYMM(collected_at)
            ORDER BY (collected_at, snapshot_id)""",
            """CREATE TABLE IF NOT EXISTS outage_events (
                snapshot_id String,
                collected_at DateTime64(3, 'UTC'),
                outage_id String,
                asn UInt32,
                start_time Nullable(DateTime64(3, 'UTC')),
                end_time Nullable(DateTime64(3, 'UTC')),
                location String,
                description String,
                severity Nullable(String),
                outage_type Nullable(String),
                outage_cause Nullable(String)
            ) ENGINE = MergeTree
            PARTITION BY toYYYYMM(collected_at)
            ORDER BY (asn, collected_at, outage_id)""",
            """CREATE TABLE IF NOT EXISTS bot_traffic (
                snapshot_id String,
                collected_at DateTime64(3, 'UTC'),
                asn UInt32,
                timestamp DateTime64(3, 'UTC'),
                series String,
                value Float64,
                normalization String,
                unit String
            ) ENGINE = MergeTree
            PARTITION BY toYYYYMM(collected_at)
            ORDER BY (asn, timestamp, collected_at)""",
            """CREATE TABLE IF NOT EXISTS outage_bot_deltas (
                snapshot_id String,
                collected_at DateTime64(3, 'UTC'),
                outage_id String,
                asn UInt32,
                start_time Nullable(DateTime64(3, 'UTC')),
                pre_mean Nullable(Float64),
                post_mean Nullable(Float64),
                traffic_delta Nullable(Float64),
                traffic_delta_pct Nullable(Float64)
            ) ENGINE = MergeTree
            PARTITION BY toYYYYMM(collected_at)
            ORDER BY (asn, collected_at, outage_id)""",
            """CREATE TABLE IF NOT EXISTS radar_api_responses (
                snapshot_id String,
                collected_at DateTime64(3, 'UTC'),
                endpoint String,
                asn Nullable(UInt32),
                payload_json String
            ) ENGINE = MergeTree
            PARTITION BY toYYYYMM(collected_at)
            ORDER BY (collected_at, endpoint, snapshot_id)""",
        ]
        for statement in statements:
            self.client.command(statement)

    @staticmethod
    def _datetime(value: Any) -> datetime | None:
        if value is None or pd.isna(value):
            return None
        return cast(datetime, pd.Timestamp(value).to_pydatetime())

    @staticmethod
    def _float(value: Any) -> float | None:
        if value is None or pd.isna(value):
            return None
        return float(value)

    def save_snapshot(
        self,
        date_range: str,
        outage_payload: list[dict[str, Any]],
        outages: pd.DataFrame,
        bot_payloads: dict[str, Any],
        bot_traffic: pd.DataFrame,
        deltas: pd.DataFrame | None = None,
    ) -> str:
        self.ensure_schema()
        snapshot_id = str(uuid4())
        collected_at = datetime.now(timezone.utc)

        outage_by_id = {str(row.get("id")): row for row in outage_payload}
        outage_rows = []
        for row in outages.to_dict("records"):
            source = outage_by_id.get(str(row.get("outage_id")), {})
            outage = source.get("outage") or {}
            outage_rows.append(
                [
                    snapshot_id,
                    collected_at,
                    str(row.get("outage_id") or ""),
                    int(row["asn"]),
                    self._datetime(row.get("start_time")),
                    self._datetime(row.get("end_time")),
                    str(row.get("location") or ""),
                    str(row.get("description") or ""),
                    source.get("severity"),
                    row.get("outage_type") or outage.get("outageType"),
                    row.get("outage_cause") or outage.get("outageCause"),
                ]
            )
        traffic_rows = [
            [
                snapshot_id,
                collected_at,
                int(row["asn"]),
                self._datetime(row["timestamp"]),
                str(row.get("series") or ""),
                float(row["value"]),
                str(row.get("normalization") or ""),
                str(row.get("unit") or ""),
            ]
            for row in bot_traffic.to_dict("records")
        ]
        delta_rows = [
            [
                snapshot_id,
                collected_at,
                str(row.get("outage_id") or ""),
                int(row["asn"]),
                self._datetime(row.get("start_time")),
                self._float(row.get("pre_mean")),
                self._float(row.get("post_mean")),
                self._float(row.get("traffic_delta")),
                self._float(row.get("traffic_delta_pct")),
            ]
            for row in (deltas if deltas is not None else pd.DataFrame()).to_dict(
                "records"
            )
        ]

        if outage_rows:
            self.client.insert(
                "outage_events",
                outage_rows,
                column_names=[
                    "snapshot_id",
                    "collected_at",
                    "outage_id",
                    "asn",
                    "start_time",
                    "end_time",
                    "location",
                    "description",
                    "severity",
                    "outage_type",
                    "outage_cause",
                ],
            )
        if traffic_rows:
            self.client.insert(
                "bot_traffic",
                traffic_rows,
                column_names=[
                    "snapshot_id",
                    "collected_at",
                    "asn",
                    "timestamp",
                    "series",
                    "value",
                    "normalization",
                    "unit",
                ],
            )
        if delta_rows:
            self.client.insert(
                "outage_bot_deltas",
                delta_rows,
                column_names=[
                    "snapshot_id",
                    "collected_at",
                    "outage_id",
                    "asn",
                    "start_time",
                    "pre_mean",
                    "post_mean",
                    "traffic_delta",
                    "traffic_delta_pct",
                ],
            )

        response_rows = [
            [
                snapshot_id,
                collected_at,
                "annotations/outages",
                None,
                json.dumps(outage_payload, default=str),
            ]
        ]
        for asn, payloads in bot_payloads.items():
            windows = payloads if isinstance(payloads, list) else [payloads]
            for window in windows:
                if isinstance(window, dict) and "payload" in window:
                    payload = window["payload"]
                    endpoint = (
                        f"bots/timeseries?{window['date_start']}/{window['date_end']}"
                    )
                else:
                    payload = window
                    endpoint = "bots/timeseries"
                response_rows.append(
                    [
                        snapshot_id,
                        collected_at,
                        endpoint,
                        int(asn),
                        json.dumps(payload, default=str),
                    ]
                )
        self.client.insert(
            "radar_api_responses",
            response_rows,
            column_names=[
                "snapshot_id",
                "collected_at",
                "endpoint",
                "asn",
                "payload_json",
            ],
        )
        self.client.insert(
            "radar_snapshots",
            [
                [
                    snapshot_id,
                    collected_at,
                    date_range,
                    len(outage_rows),
                    len(bot_payloads),
                    len(traffic_rows),
                    len(delta_rows),
                ]
            ],
            column_names=[
                "snapshot_id",
                "collected_at",
                "date_range",
                "outage_rows",
                "bot_asns",
                "bot_points",
                "delta_rows",
            ],
        )
        return snapshot_id

    def recent_snapshots(self, limit: int = 20) -> pd.DataFrame:
        limit = max(1, min(int(limit), 1000))
        return self.client.query_df(
            "SELECT * FROM radar_snapshots ORDER BY collected_at DESC LIMIT {limit:UInt32}",
            parameters={"limit": limit},
        )

    def read_snapshot(self, snapshot_id: str) -> tuple[pd.DataFrame, pd.DataFrame]:
        parameters = {"snapshot_id": snapshot_id}
        outages = self.client.query_df(
            """SELECT outage_id, asn, start_time, end_time, location, description,
                      severity, outage_type, outage_cause
               FROM outage_events
               WHERE snapshot_id = {snapshot_id:String}
               ORDER BY start_time, asn""",
            parameters=parameters,
        )
        traffic = self.client.query_df(
            """SELECT asn, timestamp, series, value, normalization, unit
               FROM bot_traffic
               WHERE snapshot_id = {snapshot_id:String}
               ORDER BY asn, timestamp""",
            parameters=parameters,
        )
        if not outages.empty:
            outages["asn"] = outages["asn"].astype(str)
            outages["start_time"] = pd.to_datetime(outages["start_time"], utc=True)
            outages["end_time"] = pd.to_datetime(outages["end_time"], utc=True)
        if not traffic.empty:
            traffic["asn"] = traffic["asn"].astype(str)
            traffic["timestamp"] = pd.to_datetime(traffic["timestamp"], utc=True)
        return outages, traffic
