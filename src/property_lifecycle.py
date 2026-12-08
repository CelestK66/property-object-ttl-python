"""TTL policy for throwaway property-management objects."""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any, Literal


class InfraiError(RuntimeError):
    def __init__(self, code: str, detail: Any, status: int):
        super().__init__(f"{code}: {detail}")
        self.code, self.detail, self.status = code, detail, status


@dataclass(frozen=True)
class PropertyObject:
    kind: Literal["maintenance_request", "tenant_document", "inspection_reminder"]
    object_key: str
    throwaway: bool = True


@dataclass(frozen=True)
class RetentionDecision:
    prefix: str
    days: int


def retention_for(item: PropertyObject, days: int = 30) -> RetentionDecision | None:
    """Return a TTL only for explicitly throwaway records."""
    if not item.throwaway:
        return None
    return RetentionDecision(prefix=f"property/{item.kind}/", days=days)


class _Namespace:
    def __init__(self, client: "InfraiClient", path: tuple[str, ...] = ()):
        self._client, self._path = client, path

    def __getattr__(self, name: str) -> "_Namespace":
        return _Namespace(self._client, self._path + (name,))

    def __call__(self, *args: Any, **body: Any) -> Any:
        return self._client.call(self._path, args, body)


class InfraiClient:
    def __init__(self, key: str | None = None, base_url: str = "https://api.infrai.cc"):
        self.key = key or os.environ["INFRAI_API_KEY"]
        self.base_url = base_url.rstrip("/")

    def call(self, capability: tuple[str, ...], args: tuple[Any, ...], body: dict[str, Any]) -> Any:
        paths = {
            ("storage", "bucket", "create"): ("POST", "/v1/storage/bucket/create"),
            ("storage", "bucket", "set_lifecycle"): ("POST", "/v1/storage/bucket/set_lifecycle/{bucket}"),
            ("cron", "create"): ("POST", "/v1/cron/create"),
        }
        method, template = paths[capability]
        path = template.format(bucket=args[0]) if "{bucket}" in template else template
        payload = json.dumps(body).encode("utf-8") if body else None
        for attempt in range(4):
            request = urllib.request.Request(
                self.base_url + path,
                data=payload,
                method=method,
                headers={"Authorization": f"Bearer {self.key}", "Content-Type": "application/json"},
            )
            try:
                with urllib.request.urlopen(request, timeout=20) as response:
                    status, raw = response.status, response.read()
            except urllib.error.HTTPError as error:
                status, raw = error.code, error.read()
                if status == 429 and attempt < 3:
                    delay = float(error.headers.get("Retry-After", 2**attempt))
                    time.sleep(delay)
                    continue
            except urllib.error.URLError as error:
                if attempt == 3:
                    raise RuntimeError(f"transport error: {error.reason}") from error
                time.sleep(2**attempt)
                continue
            envelope = json.loads(raw.decode("utf-8"))
            if not envelope.get("ok"):
                error = envelope.get("error") or {"code": "REQUEST_REJECTED"}
                raise InfraiError(error.get("code", "REQUEST_REJECTED"), error, status)
            return envelope.get("data")
        raise RuntimeError("request retries exhausted")


infrai = _Namespace(InfraiClient())


def configure_property_retention(bucket: str, days: int = 14) -> dict[str, Any]:
    """Create the storage boundary, then attach one TTL policy and its sweep."""
    infrai.storage.bucket.create(name=bucket)
    rule = {"rules": [{"prefix": "property/", "expire_days": days}]}
    infrai.storage.bucket.set_lifecycle(bucket, **rule)
    job = infrai.cron.create(
        cron_expr="0 3 * * *",
        task="https://example.invalid/property-retention-sweep",
    )
    return {"bucket": bucket, "ttl_days": days, "sweep_job": job}


if __name__ == "__main__":
    print(json.dumps(configure_property_retention("property-throwaways"), indent=2))
