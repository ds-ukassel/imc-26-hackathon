import os
from pathlib import Path
from typing import Any

import requests
from dotenv import load_dotenv
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

load_dotenv(Path(__file__).with_name(".env"))


class RadarClient:
    base_url = "https://api.cloudflare.com/client/v4/radar"

    def __init__(
        self,
        api_token: str | None = None,
        api_email: str | None = None,
        api_key: str | None = None,
        timeout: int = 30,
    ) -> None:
        api_token = api_token or os.getenv("CLOUDFLARE_API_TOKEN")
        api_email = api_email or os.getenv("CLOUDFLARE_API_EMAIL")
        api_key = api_key or os.getenv("CLOUDFLARE_API_KEY")
        if not api_token and not (api_email and api_key):
            raise RuntimeError(
                "Set CLOUDFLARE_API_TOKEN or both CLOUDFLARE_API_EMAIL and "
                "CLOUDFLARE_API_KEY in .env."
            )
        if timeout < 1:
            raise ValueError("timeout must be positive")

        headers = {"Accept": "application/json"}
        if api_token:
            headers["Authorization"] = f"Bearer {api_token}"
        else:
            assert api_email is not None and api_key is not None
            headers["X-Auth-Email"] = api_email
            headers["X-Auth-Key"] = api_key

        retry = Retry(
            total=3,
            backoff_factor=0.5,
            status_forcelist=(429, 500, 502, 503, 504),
            allowed_methods=frozenset({"GET"}),
            respect_retry_after_header=True,
        )
        self.session = requests.Session()
        self.session.headers.update(headers)
        self.session.mount("https://", HTTPAdapter(max_retries=retry))
        self.timeout = timeout

    def _get(self, path: str, params: dict[str, Any]) -> dict[str, Any]:
        try:
            response = self.session.get(
                f"{self.base_url}{path}", params=params, timeout=self.timeout
            )
            response.raise_for_status()
            payload = response.json()
        except requests.HTTPError as error:
            details = error.response.text if error.response is not None else str(error)
            raise RuntimeError(f"Cloudflare Radar request failed: {details}") from error
        except requests.RequestException as error:
            raise RuntimeError(f"Cloudflare Radar request failed: {error}") from error
        except ValueError as error:
            raise RuntimeError("Cloudflare Radar returned invalid JSON") from error

        if not payload.get("success"):
            raise RuntimeError(
                f"Cloudflare Radar API error: {payload.get('errors', payload)}"
            )
        return payload["result"]

    def get_outages(
        self,
        date_range: str = "7d",
        limit: int = 100,
        asn: int | None = None,
        offset: int = 0,
    ) -> list[dict[str, Any]]:
        if limit < 1:
            raise ValueError("limit must be positive")
        if offset < 0:
            raise ValueError("offset cannot be negative")
        params: dict[str, Any] = {
            "dateRange": date_range,
            "limit": limit,
            "offset": offset,
            "format": "JSON",
        }
        if asn is not None:
            if asn < 1:
                raise ValueError("asn must be a positive integer")
            params["asn"] = asn
        result = self._get("/annotations/outages", params)
        return result.get("annotations", [])

    @staticmethod
    def _validate_asn(asn: int | str) -> int:
        try:
            asn_number = int(asn)
        except (TypeError, ValueError) as error:
            raise ValueError("asn must be a positive integer") from error
        if asn_number < 1:
            raise ValueError("asn must be a positive integer")
        return asn_number

    def get_bot_traffic(
        self,
        asn: int | str,
        date_range: str = "7d",
    ) -> dict[str, Any]:
        asn_number = self._validate_asn(asn)
        return self._get(
            "/bots/timeseries",
            {"asn": asn_number, "dateRange": date_range, "format": "JSON"},
        )

    def get_bot_traffic_window(
        self,
        asn: int | str,
        date_start: str,
        date_end: str,
        agg_interval: str = "1h",
    ) -> dict[str, Any]:
        if not date_start or not date_end:
            raise ValueError("date_start and date_end are required")
        if agg_interval not in {"15m", "1h", "1d", "1w"}:
            raise ValueError("agg_interval must be 15m, 1h, 1d, or 1w")
        return self._get(
            "/bots/timeseries",
            {
                "asn": self._validate_asn(asn),
                "dateStart": date_start,
                "dateEnd": date_end,
                "aggInterval": agg_interval,
                "format": "JSON",
            },
        )

    def get_bot_summary(
        self,
        asn: int | str,
        date_range: str = "7d",
        dimension: str = "BOT_CATEGORY",
    ) -> dict[str, Any]:
        asn_number = self._validate_asn(asn)
        dimension = dimension.upper()
        if dimension not in {"BOT", "BOT_KIND", "BOT_OPERATOR", "BOT_CATEGORY"}:
            raise ValueError(
                "dimension must be BOT, BOT_KIND, BOT_OPERATOR, or BOT_CATEGORY"
            )

        return self._get(
            f"/bots/summary/{dimension}",
            {"asn": asn_number, "dateRange": date_range, "format": "JSON"},
        )
