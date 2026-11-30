# Independent backend setup

Clone the API and supplied data into sibling directories (GitHub access is required for private repositories):

```sh
git clone https://github.com/MohamedKasabgy/mersad-backend.git
git clone https://github.com/MohamedKasabgy/mersad-data.git
cd mersad-backend
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.lock
MERSAD_DATA_DIR=../mersad-data MERSAD_SERIAL_DISABLED=1 ./run.sh
```

Open `http://127.0.0.1:8765/docs` or `/api/health`. A fresh SQLite database is created in `data/`; no accounts, passwords, live trips, coordinates or signing secrets are supplied. Register your own accounts through the API. New managers remain pending until the local operator uses `company_review.py` as described in the README.

`MERSAD_DATA_DIR` is **mandatory for the independent sibling layout**: the legacy code fallback is `../mersad_data`, while `start-lan.sh` historically defaults to `../datasets`. Neither matches GitHub's default clone directory `../mersad-data`. The data repository already includes normalized artifacts, so regeneration is optional. Without it, the core API can run but the research dataset list is empty.

For a phone/company website on the same LAN on macOS:

```sh
MERSAD_DATA_DIR=../mersad-data MERSAD_SERIAL_DISABLED=1 ./start-lan.sh
```

Use your Mac's own Bonjour hostname in the app build and browser URL; the example hostname in the README belongs to the original acceptance machine. `MERSAD_ALLOWED_ORIGINS` can explicitly list the website origin. Keep serial disabled when the phone owns BLE capture. For a USB bench, enable serial deliberately and set `MERSAD_SERIAL_PORT` to your actual port; the firmware uploader and backend must not own that port together.

Run all backend tests without a live server or device:

```sh
MERSAD_DATA_DIR=../mersad-data MERSAD_SERIAL_DISABLED=1 MERSAD_DATABASE=/tmp/mersad-test-only.sqlite3 PYTHONPYCACHEPREFIX=/tmp/mersad-pycache .venv/bin/python -m pytest -q tests
```

The fixtures use temporary databases. The provenance test reads unchanged ZIPs from `$MERSAD_DATA_DIR/originals`; override `MERSAD_TEST_ORIGINAL_DATA_DIR` if they are elsewhere. It checks each archive SHA256 against the delivered manifest before comparing units/rows. Repository verification reran **60 tests successfully in6.69s**, using the sibling data clone and an existing exact-lock Python environment; no live database, network port or serial device was used. This was not a new dependency-install or vehicle-validation run.

The rider app and company website are separate repositories. They consume this HTTP API and do not require a shared UI repository: [mersad-app](https://github.com/MohamedKasabgy/mersad-app), [mersad-website](https://github.com/MohamedKasabgy/mersad-website). See [mersad-project](https://github.com/MohamedKasabgy/mersad-project) for the component index.

ملخص: شغّل هذا المستودع وحده، ثم اربط `../mersad-data` بالمتغير المذكور. الاختبارات الستون نجحت بقاعدة مؤقتة؛ بيانات التشغيل الحقيقية وبيانات الدخول غير مرفقة.
