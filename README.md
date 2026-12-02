# MERSAD backend

Independent repository: [MohamedKasabgy/mersad-backend](https://github.com/MohamedKasabgy/mersad-backend). Start with [REPOSITORY.md](REPOSITORY.md) for clone, dependency, data-path and test commands.

ملخص: هذا مستودع الباك إند المستقل. قاعدة التشغيل والحسابات خاصة وغير مرفقة؛ اربط مستودع البيانات المنفصل بمتغير `MERSAD_DATA_DIR`.

This service stores accounts, company membership, trips, sensor samples and review events in SQLite. The Flutter app and the ESP32 firmware are separate sibling projects. The supplied research recordings stay in `../mersad-data`; replay never inserts demonstration recordings into real trips.

## Run locally

Use Python 3.12 or later. From this directory run:

```sh
MERSAD_DATA_DIR=../mersad-data MERSAD_SERIAL_DISABLED=1 ./run.sh
```

The script installs the pinned dependencies into `.venv` if it does not exist and starts `http://127.0.0.1:8765`. API documentation is at `/docs`. The database defaults to `data/mersad.sqlite3`; override it with `MERSAD_DATABASE`.

For the authorized iPhone bench test on the same trusted local network:

```sh
MERSAD_DATA_DIR=../mersad-data MERSAD_SERIAL_DISABLED=1 ./start-lan.sh
```

Build the native app with `API_BASE=http://mhmds-macbook-air.local:8765` on this Mac, and open the company website at `http://mhmds-macbook-air.local:8080`. The lowercase Bonjour hostname survives DHCP address changes while both devices remain on the same local network. `start-lan.sh` reads the Mac LocalHostName and current en0 address, allowing the canonical website origin plus a current-IP diagnostic fallback. An explicit `MERSAD_ALLOWED_ORIGINS` overrides those defaults. Native iOS requests do not use browser CORS; the company website's different API port still requires its exact origin. Localhost browser origins remain allowed by default. If the Mac is renamed or multicast is blocked on the network, verify discovery before changing the build endpoint; no static-IP or OS network changes are required.

`MERSAD_SERIAL_PORT` defaults to `/dev/cu.usbserial-0001`. Set `MERSAD_SERIAL_DISABLED=1` when another process owns the device or when running tests. Never run the USB reader alongside a flashing or diagnostic process.

`run.sh` keeps Python bytecode caches in a temporary directory. This avoids a verified environment problem where reads of existing project `.pyc` files blocked on this Mac. `PYTHONPYCACHEPREFIX` and `MERSAD_PYTHON` may be supplied explicitly. On this development Mac, some source files in the project virtual environment also blocked on reads; a fully copied runtime outside Documents was verified successfully. It is optional elsewhere. To recreate that runtime portably with the same dependencies, run:

```sh
uv venv --python python3.12 /tmp/mersad-backend-runtime
uv pip sync --link-mode copy --python /tmp/mersad-backend-runtime/bin/python requirements.lock
MERSAD_PYTHON=/tmp/mersad-backend-runtime/bin/python ./run.sh
```

## Accounts and ownership

Register with `POST /api/auth/register` using `name`, `email`, `phone`, `password` (8–128 characters), and role `manager` or `rider`. A manager account creates a company and a shareable company code. A rider links using `POST /api/companies/link`. Login returns a seven-day bearer token. Passwords use salted PBKDF2; only token hashes are stored server-side.

Trip, event, rider, report and fleet-position endpoints check rider ownership or the manager's company scope. Managers cannot modify another rider's trip. `/api/telemetry` is a local bench monitor: LAN callers need authentication; loopback diagnostic access is available without a token. This development service is intended for a trusted LAN. Public hosting needs HTTPS, production account verification, device provisioning, abuse controls and an email/SMS provider.

## Trip recording contract

Create a trip with `POST /api/trips`:

```json
{
  "pickup": "Pickup description",
  "destination": "Destination description",
  "company_id": null,
  "capture_transport": "ble",
  "speed_limit_kph": null,
  "planned_route": []
}
```

`capture_transport` is `ble`, `phone`, or `usb`. BLE trips accept BLE sensor frames and phone-only fallback frames. USB trips use the backend USB adapter. This prevents the same ESP32 measurements being recorded twice through USB and Bluetooth. `POST /api/trips/{id}/capture-transport` changes the transport while the trip is still planned.

`POST /api/trips/{id}/start` accepts optional `started_at` and `/finish` accepts optional `completed_at`. Both are timezone-aware ISO timestamps. Persist the ordered start operation, sample batches, and finish operation on the phone. Repeating an already-applied start or finish returns the saved state without restarting the trip or changing its times; a conflicting explicit timestamp returns 409.

Upload up to 500 samples with `POST /api/trips/{id}/samples`. A batch is one database transaction. Frames are ordered by capture time within the batch. Duplicate or already-past frames are ignored; the response reports `accepted` and `ignored`. Frames before trip start are ignored. A timestamp over 30 seconds in the future rejects the transaction. Measurements are unique by trip, transport, boot identity and device clock, so an ESP32 reboot does not collide with earlier measurements.

## Dual GPS sample example

```json
{
  "captured_at": "2026-11-30T14:00:00Z",
  "device_ms": 125000,
  "boot_id": "esp32-boot-identity",
  "source": "ble",
  "sensor_age_ms": 12,
  "clock_uncertainty_ms": 20,
  "accel": [0.1, 0.2, 9.8],
  "gyro": [0.01, 0.02, 0.0],
  "linear_accel": [0.1, 0.2, 0.0],
  "motion_window": {
    "start_ms": 123000, "end_ms": 124000, "sample_count": 50,
    "peak_mps2": 1.4, "gyro_peak_radps": 0.2,
    "over_threshold_ms": 0, "rms_mps2": 0.3
  },
  "external_gps": {
    "captured_at": "2026-11-30T13:59:59.8Z",
    "fix_ok": true,
    "latitude": 21.54,
    "longitude": 39.20,
    "horizontal_accuracy_m": 12,
    "speed_mps": 10,
    "speed_accuracy_mps": 0.5
  },
  "phone_gps": {
    "captured_at": "2026-11-30T14:00:00Z",
    "fix_ok": true,
    "latitude": 21.54001,
    "longitude": 39.20001,
    "horizontal_accuracy_m": 5,
    "speed_mps": 10.1,
    "speed_accuracy_mps": 0.4
  }
}
```

`captured_at` is the normalized motion/frame capture time, not its upload time. `device_ms` and `boot_id` retain the sensor clock identity. GPS records have their own capture timestamps. Optional `time_source` is `gps_utc`, `receipt_age`, or `phone`, with optional finite `time_accuracy_ms`. The USB adapter uses a fully resolved firmware GPS UTC timestamp when available and parseable, otherwise receipt time minus reported PVT age. Receipt-based fallback includes roughly one polling phase (up to about 1 second) plus transport uncertainty; it is not precise hardware epoch synchronization. Acceleration is m/s² and angular speed is rad/s. Unknown values are `null`; negative placeholder speeds are rejected. Raw acceleration includes gravity; only a real gravity-removed report belongs in `linear_accel`.

The service retains both original GPS records and derives flat selected fields. A reading is eligible if it has a valid fix, coordinates, an accuracy estimate ≤50 m, and a GPS timestamp between 1 second ahead and 3 seconds old relative to the motion frame. It keeps the previous eligible source unless the competing accuracy estimate improves by more than 30%. It falls back immediately when the previous source is no longer eligible. Coordinates are never averaged. Accuracy estimates from different devices are estimates, not a calibrated shared confidence distribution.

The selected fields are `position_source`, `position_captured_at`, `fix_ok`, `latitude`, `longitude`, `horizontal_accuracy_m`, `speed_mps`, and `speed_accuracy_mps`. Trip detail responses return the two original GPS objects and the selected fields together.

## Prototype event rules

All detected events are potential events for review. Vehicle mounting, thresholds and sampling rates require validation on real rides.

- Braking or acceleration uses a same-source GPS speed change of at least 3 m/s² over 0.5–3 seconds. Position accuracy must be ≤25 m. Repeated GPS timestamps, a source change, or a device reboot reset the derivative comparison. Reported speed uncertainty over 2 m/s suppresses selected speed.
- Speeding requires an explicitly configured trip speed limit, with a 3 km/h tolerance. There is no invented road-limit lookup.
- Route deviation requires a supplied planned polyline and a valid position over 100 m from it. Trip creation does not geocode or invent routes from pickup text.
- A potential motion event requires a completed 1-second gravity-removed motion window, at least 20 sensor samples, peak acceleration over 4 m/s², and at least 200 consecutive milliseconds over that threshold. Firmware breaks a run on a sensor timestamp gap over 50 ms. Window age must be ≤2.5 seconds. The event timestamp maps the window end to the normalized frame clock; nearby valid GPS is attached only within 3 seconds. Instantaneous 1 Hz snapshots and gravity-inclusive acceleration alone cannot trigger this rule. The ESP32 requests sensor reports every 20 ms, but publishes 1 Hz snapshots plus these window aggregates; continuous 50 Hz waveforms are not stored.
- Events of the same kind have a 10-second cooldown. Repeated rider patterns need at least three events across two trips. A hotspot needs at least three events involving two distinct riders in the same approximately 100 m coordinate cell. These are transparent review rules, not a trained model.

## Main read endpoints

- `/api/me`, `/api/companies`, `/api/trips`, `/api/events`, `/api/riders`
- `/api/trips/{id}`: up to the latest 2,000 stored samples plus trip events
- `/api/fleet/positions`: manager-only latest valid selected position per accessible rider; active trips are preferred, with `age_s`, `fresh`, and `trip_state`
- `/api/analytics`, `/api/reports.csv`
- `/api/datasets`, `/api/datasets/{id}/preview`, `/api/datasets/{id}/download`

Dataset replay exposes 0.1-second bin means with separate peak/minimum envelopes. Its explicit motion-candidate windows are exploratory and are not validated event annotations. See `../mersad-data/audit-report.html` for data reconciliation and limitations.

## Verify

```sh
MERSAD_DATA_DIR=../mersad-data MERSAD_SERIAL_DISABLED=1 MERSAD_DATABASE=/tmp/mersad-test-only.sqlite3 PYTHONPYCACHEPREFIX=/tmp/mersad-pycache .venv/bin/python -m pytest -q tests
```

The tests exercise account/session and tenant boundaries, real trip persistence, speed/braking rules, invalid GPS handling, gravity suppression, dual-source selection and source switching, stale/future timestamps, source-specific recording, offline time preservation, migration, idempotent operations, atomic batches and dataset provenance/normalization. `validation-results.json` records the executed result.

## Stable runtime on this Mac

Historical acceptance environment only. Independent clones use the commands in `REPOSITORY.md`; they do not need the original workspace, iCloud staging or private review-account files. `stage_runtime.py` retains the old bundled-layout convention; for separate repositories configure `MERSAD_DATA_DIR` explicitly instead.

The source workspace is in iCloud-synchronized Documents. Active source files became `dataless`, causing reads to block. `python3 stage_runtime.py` materializes and copies the backend and prepared recordings into `~/Library/Application Support/MERSAD`, leaving source files and runtime databases intact. The staged database lives outside iCloud. Set `MERSAD_DATA_DIR` to the staged `datasets` directory.

The service runs from the stable backend directory using its own exact-lock Python3.12 `.venv`. Its database is `backend/data/mersad.sqlite3`. Run `start-lan.sh` there to restart the authorized LAN service. Local review credentials are kept separately in `private/review-accounts.json` with mode0600. A real stationary USB bench captured12 stored samples with46–48 motion measurements per window and no false events. Indoor GPS had no fix; this was not a driving or speed/braking validation. Restart retained the completed trip and11 datasets.

## Account identifiers and optional registration details

Schema5 preserves existing users/trips and assigns each rider a stable unique public ID (`MR` plus six uppercase hexadecimal characters). Login accepts that rider ID, a normalized Saudi/international phone number, or the original email field. `identifier` is an optional login-body alias. Populated phone numbers must be unique for new registrations/profile edits; ambiguous duplicate legacy phone numbers cannot sign in and remain available through email.

Register accepts optional `national_id` (ten digits beginning1/2), `driving_license` (maximum30characters), and `commercial_registration` (ten digits), with role-appropriate validation. Managers can send `company_name` separately from their personal `name`. These records are self-declared and confer no identity, company approval, or verification status. Private identifiers are returned only in the authenticated owner's session and `/me`, never manager rider lists, company lists, trips or reports. `/me` supports updating these optional details while preserving omitted metadata.

## Company settings and real report exports

Schema6 adds per-user saved preferences. `GET/PATCH /api/me/preferences` reads/writes `high_risk_alerts`, `daily_summary_email`, and `language` (`English` or `العربية`). The response always marks `email_delivery_configured:false`: saving an email preference does not send an email. No SMTP or SMS delivery provider is configured.

`POST /api/me/password` accepts `current_password` and `new_password` (8–128characters), verifies the current hash, changes it, and revokes the account's other sessions. The calling session remains valid. `PATCH /api/companies/{id}` accepts `{name}` only from the owning manager. `/me` supports unique validated email editing and optional commercial registration.

Authenticated `GET /api/reports/export` accepts `type=trips|riders|events|route_compliance|patterns|hotspots`, `format=csv|pdf|xlsx`, `period=last7|last30|this_month`, and optional `company_id`, `rider_id`, `event_type`. All rows are constrained by authenticated ownership before filters. Last7/30are rolling days; This month starts at the Asia/Riyadh month boundary. A rider roster is current membership with period measurements. Trips missing a start time have no period attribution. Route reports return unknown without a planned route or valid location evidence and do not invent a compliance percentage.

Files are real UTF8 CSV, embedded-font PDF, or XLSX. CSV and workbook cells prevent spreadsheet formula injection. Arabic PDF text is shaped and bidirectionally displayed with bundled Noto Sans Arabic (SIL Open Font License included). PDF generation is serialized to protect the shared TrueType font state. Report scope/method and unknown evidence are included in PDF/XLSX. The Flutter `exportReport` method keeps response bytes intact and rejects results arriving after an account/token change.


## Rider biometric sign in

Schema7 adds optional device credentials. `POST /api/auth/biometric/enroll` requires the authenticated rider plus `current_password` and a `device_id` of8–128 ASCII characters. It returns a random credential once, its ID and a30-day expiry; SQLite stores only its SHA256 hash. Enrolling again rotates that rider/device pair. `POST /api/auth/biometric/login` accepts `credential`, role `rider`, and optional `identifier` (email/phone/public rider ID), returning a normal session only when the protected owner and typed identity match. `POST /api/auth/biometric/revoke` accepts an optional credential ID and checks rider ownership. Password change revokes all biometric credentials. Normal logout revokes the bearer session while preserving the device credential for a later OS-protected login.

The native app enrolls only after the user taps the existing biometric button and then signs in successfully with a password. The returned secret is saved only in the iOS Keychain, protected by the current biometric enrollment and a device passcode; ordinary app preferences contain no biometric credential. The protected envelope binds the credential to the API issuer and account. Native FaceID hardware behavior still needs a device check after the final build; backend and mocked platform-channel regressions pass. Missing SMTP/SMS providers do not report a message as sent.


## Internal company approval

Schema8 migrates existing companies as approved, preserving the project's existing review accounts and linked trips. New manager registrations default to pending. Clients cannot set approval status. Session and `/api/me` return the owner's `company_status` and `account_created_at`; pending managers may view/edit their own account but cannot read company codes, company workspace data, telemetry or report exports. Riders cannot join a pending code. Approval here means an internal project administrator has reviewed the account; it does not establish government or commercial-registry verification.

The operator reviews outside the product interface:

```sh
PYTHONPYCACHEPREFIX=/tmp/mersad-pycache .venv/bin/python company_review.py list
PYTHONPYCACHEPREFIX=/tmp/mersad-pycache .venv/bin/python company_review.py approve COMPANY_ID --note "Record the actual internal review performed"
```

Approval records its timestamp and note in SQLite. It is idempotent and survives restart. No public approval endpoint exists. The UnderReview page checks status every10seconds while open; it uses actual creation time and does not promise email delivery or a fabricated review deadline. Approved accounts receive the source CompanyCode state. The optional `MERSAD_TEST_AUTO_APPROVE_COMPANIES=1` is honored only together with `MERSAD_SERIAL_DISABLED=1` for isolated automated test fixtures; neither variable is enabled in the durable LAN runtime.

`GET /api/reports/summary` accepts the same type/period/company/rider/event filters as export and returns `record_count`, `event_counts`, `period_start`, `period_end` from the identical tenant-scoped collector. Counts reflect available recorded facts and never supply invented route compliance.

Analytics pattern records contain a stable deterministic `id`, `rider_id`, `event_ids`, and `trip_ids`. UI joins use these identities instead of names so two riders with the same display name remain distinct. The grouping threshold remains at least3events across2trips; adding IDs does not imply a validated classifier.


## Optional self-selected profile photo

Schema9 adds nullable `avatar_base64` only to the authenticated owner's session and `/api/me` response. `PATCH /api/me` accepts raw standard base64 JPEG/PNG up to200KiB decoded. Pillow verifies the image, rejects malformed/oversized dimensions (4096px per edge and4194304pixels), applies EXIF orientation, shrinks to512px, removes metadata and stores a canonical JPEG. Omitted photo preserves the current image; explicitnull clears it. Company/fleet/rider lists, events and reports never contain the image. A profile photo conveys no identity verification.

The app reads a photo only after the existing source camera control opens the OS picker and the user selects one. AppState sends `updateProfile(photoBase64:...)` and commits only the canonical successful response for the same session/owner. Its cached image is bound to the stored owner ID and cleared on logout. Rejected or late uploads preserve the current account state. Automated image tests use isolated temporary databases; no real user's photo is selected or uploaded.

Company-scoped rider, trip, event and fleet DTOs expose `public_rider_id` for display. This is the same stable MRxxxxxx rider login ID returned by that rider's `/me`. Internal `id`/`rider_id` values remain unchanged for API lookups and ownership checks. Public display IDs do not expand company access or expose private profile metadata.


## DHCP-independent LAN endpoint on this Mac

Canonical API: `http://mhmds-macbook-air.local:8765`; company website: `http://mhmds-macbook-air.local:8080`. Confirm with `scutil --get LocalHostName`, `dscacheutil -q host -a name mhmds-macbook-air.local`, then `curl --noproxy '*' http://mhmds-macbook-air.local:8765/api/health`. Device-side reachability must be checked after the native build on the same network. The endpoint is build configuration; a stale cached numeric IP must not override a newly built endpoint.

Restart from this directory with `./start-lan.sh`. It preserves supplied host/port/serial/data/origin overrides and uses the same default database/serial device. Restarting the service does not finish active trips. Phone recording queues retain captured times while the network is unavailable. Changing the endpoint alias can require re-enabling biometric login because its protected credential is bound to the API issuer.

## Team Demo

Run `./run-demo.sh` to start the separate demo API on port `8767`. It uses
`data/demo/demo.sqlite3`, disables the serial reader, and presents only
`/demo/api/` routes. The ordinary `MERSAD_DATABASE` setting does not select
the demo database. SQLite checks the database mode before opening either
environment for use.

On first start, the script creates `data/demo/accounts.json` with one manager
and five rider accounts. Share each test login privately with the team. The
database and the credential file stay in the ignored local data directory.
Use a distinct `MERSAD_DEMO_DIR` for another demo instance.

For a team session on your local network, start it with the hostname or IP
the phones can reach and allow your website's exact origin, for example:

```sh
MERSAD_HOST=0.0.0.0 MERSAD_ALLOWED_ORIGINS=http://your-mac.local:8081 ./run-demo.sh
```

Build the [rider app](https://github.com/MohamedKasabgy/mersad-app/tree/demo)
and [company website](https://github.com/MohamedKasabgy/mersad-website/tree/demo)
from their `demo` branches with `MERSAD_DEMO=true` and
`API_BASE=http://your-mac.local:8767`. The app creates a simulated trip scoped
to the signed-in rider. Use **Trips → New demo trip → Generate Route → Start
Trip**. The server records one point per second, including a 54 km/h peak,
a braking event, and a stop. Let it run for 25 seconds before ending the trip
to see the complete route. Demo accounts and observations never enter the
ordinary service. The simulation does not request Bluetooth or phone GPS.

In the company website, sign in as the demo manager and open
**Riders & Trips → the demo rider → the trip**. Trip Review updates the map,
maximum speed, and event timeline as readings arrive. **Risky Events**
also lists the detected braking event. The rider can end the trip and
create a fresh run. Keep the server running while the team tests.
