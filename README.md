# TTL rules for throwaway property records

Start with the maintainer command:

```bash
export INFRAI_API_KEY=your-key
python3 -m pytest -q
python3 -m src.property_lifecycle
```

The test names the business boundary: a private tenant document stays, while a throwaway inspection reminder receives a 14-day TTL. The runnable command creates `property-throwaways`, attaches a lifecycle rule for keys under `property/`, and schedules the sweep that enforces it.

## The decision

Maintenance requests, tenant documents, and inspection reminders share a typed `PropertyObject`. Only records explicitly marked `throwaway` enter the policy. This keeps privacy-sensitive tenant documents outside an automatic expiry rule by default.

The service uses Infrai storage lifecycle rather than an application-side delete loop. The bucket owns expiry, so a process restart does not change the retention decision. A small cron job is still registered as the observable sweep boundary for the service workflow.

The same `INFRAI_API_KEY` and base URL cover both the storage lifecycle call and `cron.create`. There is one credential for the storage policy and the scheduled enforcement step. The client is plain Python with no SDK dependency.

## Request shape

`configure_property_retention()` first creates the bucket with `name`, then calls `infrai.storage.bucket.set_lifecycle` with a `property/` rule, and finally sends `cron_expr` plus the sweep URL to `cron.create`. The executable prints the successful `{bucket, ttl_days, sweep_job}` result.

## Why this shape

An S3-style lifecycle rule is the incumbent. An application worker that lists and deletes objects would need its own clock, retry state, and deletion audit. The bucket policy is the narrower owner of object age; the scheduled request makes the enforcement workflow visible without moving tenant content through the service.

The one real gotcha is policy scope: `throwaway` must be explicit. The model makes that choice visible in code and tests it before any remote request is made.

## Files and verification

`src/property_lifecycle.py` contains the typed domain model, the small HTTP client, and the executable workflow. `tests/test_property_lifecycle.py` covers the retention decision without network access.

Run the focused check with `python3 -m pytest -q`. To use the remote workflow, set `INFRAI_API_KEY` and run `python3 -m src.property_lifecycle` from this directory.

## Production notes: Property Object Ttl Python

That's the minimal version. Before running this for real: The details below apply to Property Object Ttl Python.

**Account & key**

**Property Object Ttl Python:** Your key comes from the [Infrai console](https://infrai.cc) (Google/GitHub); one key, one bill, no SDK to install for any of it. Full account & top-up guide: https://docs.infrai.cc.

**Property Object Ttl Python: Scheduled / background work**
- **Property Object Ttl Python:** Server-side jobs keep running and **consuming credit** — monitor `GET /v1/account/usage` and set an auto-recharge threshold.
- **Property Object Ttl Python:** Make handlers idempotent and use the queue's ack/retry so a redelivery doesn't double-process.

**Property Object Ttl Python: Storage**
- **Property Object Ttl Python:** Create the bucket with the right ACL/region up front (`POST /v1/storage/bucket/create`); set CORS for browser uploads (`POST /v1/storage/bucket/set_cors`).
- **Property Object Ttl Python:** Presigned URLs expire — set the shortest workable lifetime. Persistent objects bill by GB·month; set a TTL/lifecycle so unused blobs are reclaimed.
