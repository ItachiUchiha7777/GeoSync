# GeoSync

**Automated Integration and Intelligent Harmonization of Multi-Source Geospatial Data for Urban Land Record Management.**

GeoSync is a lightweight Django prototype that brings municipal, survey, satellite and GIS datasets into one clean, searchable urban land registry. It combines a modern SaaS-style dashboard with an interactive Leaflet map, CSV import validation and a simple Python-based data-quality engine.

---

## Highlights

- **Dashboard** — parcel counts, verified/pending totals, data source count, map preview, recent updates, integration activity and quick actions.
- **Land records CRUD** — add, view, edit, delete, search and filter parcels; mark records as verified.
- **Interactive GIS map** — OpenStreetMap tiles, colour-coded parcel markers, clickable popups, live list/marker filtering and zoom controls.
- **Multi-source integration** — manage municipal, satellite, survey and GIS data sources and upload CSV files.
- **CSV validation** — required headers, duplicate parcel IDs, numeric areas, land-use values and coordinate ranges are checked on upload. Every upload keeps an import log.
- **Data harmonization** — detects missing fields, duplicate parcel IDs (ignoring case/spaces/punctuation), incomplete coordinates, invalid coordinates and inconsistent records. Produces a 0–100 quality score.
- **Reports** — Chart.js charts for monthly registrations, verification status, land-use distribution and data-quality statistics, plus a printable layout.
- **Authentication** — Django session authentication with a styled login page, profile editing and password change.
- **Responsive UI** — Tailwind CSS, Lucide icons, rounded cards, navy/blue/green palette and a collapsible mobile sidebar.

---

## Tech stack

| Layer | Technology |
|---|---|
| Backend | Python, Django |
| Frontend | Django templates, Tailwind CSS (CDN) |
| Database | SQLite |
| Maps | Leaflet.js + OpenStreetMap |
| Icons | Lucide |
| Charts | Chart.js (CDN) |

No React, REST API, microservices or extra infrastructure — just Django views, templates, forms and models.

---

## Quick start

> Requires **Python 3.12+**. Tailwind CSS, Leaflet, Chart.js and Lucide are vendored under `static/vendor/` and `static/css/tailwind.css`, so the app runs without a CDN. Only the optional Google Fonts stylesheet and the OpenStreetMap basemap tiles need network access.

```bash
# 1. Create and activate a virtual environment
python -m venv .venv

# Windows
.venv\Scripts\activate
# macOS / Linux
source .venv/bin/activate

# 2. Install dependencies
pip install -r requirements.txt

# 3. Apply migrations
python manage.py migrate

# 4. Create demo data + admin account
python manage.py seed_demo

# 5. Run the development server
python manage.py runserver
```

Open **http://127.0.0.1:8000/** and sign in.

### Demo credentials

| Username | Password |
|---|---|
| `admin` | `admin123` |

The demo account is a Django superuser, so `/admin/` is also available.

### Rebuild the demo dataset

```bash
python manage.py seed_demo --reset
```

This clears parcels and data sources (but keeps users) and reseeds the demo records, including deliberate quality issues for the harmonization page.

---

## Pages

| Route | Page |
|---|---|
| `/login/` | Login |
| `/` | Dashboard |
| `/parcels/` | Land records list, search and filters |
| `/parcels/add/` | Add land parcel |
| `/parcels/<id>/` | Parcel detail with map and quality findings |
| `/parcels/<id>/edit/` | Edit land parcel |
| `/map/` | Interactive GIS map |
| `/sources/` | Data sources + CSV upload |
| `/harmonization/` | Data quality checks and flagged records |
| `/reports/` | Charts and statistics |
| `/settings/` | Profile, password and system information |

---

## CSV import format

Upload a UTF-8 CSV from **Data Sources → Upload a CSV dataset**. A sample file is included and can be downloaded from the upload page:

`static/sample_data/sample_land_parcels.csv`

Required headers:

```csv
parcel_id,owner_name,address,area,land_use,survey_number,latitude,longitude,verification_status
```

Notes:

- Only `parcel_id` is required per row. Other values may be blank and will be flagged by harmonization.
- `verification_status` is optional and defaults to `pending`.
- Column aliases such as `lat`, `lng`, `owner`, `property_address` and `survey_no` are accepted.
- `land_use` accepts Residential, Commercial, Industrial or Agricultural (case-insensitive).
- Rows with a duplicate parcel ID, an invalid area, an unknown land use or out-of-range coordinates are skipped and listed in the import log.
- Missing coordinates are allowed on import and are flagged by the harmonization engine.

### How the quality score works

Each parcel starts at **100 points**. Deductions are applied for each problem found, and the registry score is the average across all parcels:

| Finding | Deduction |
|---|---|
| Missing required fields | −15 |
| Duplicate parcel ID | −25 |
| Incomplete coordinates | −15 |
| Invalid coordinates | −30 |
| Inconsistent values (area ≤ 0 / unknown land use) | −25 |

Duplicate IDs are compared after removing spaces, dashes, underscores and letter case — for example `P-1015`, `p 1015` and `p_1015` are treated as the same ID.

---

## Models

### `LandParcel`

| Field | Type |
|---|---|
| `parcel_id` | CharField (unique by form validation) |
| `owner_name` | CharField |
| `address` | TextField |
| `area` | DecimalField (m²) |
| `land_use` | CharField with choices |
| `survey_number` | CharField |
| `latitude` / `longitude` | FloatField |
| `verification_status` | pending / verified / rejected |
| `data_source` | ForeignKey → `DataSource` (optional) |
| `created_at` / `updated_at` | DateTimeField |

### `DataSource`

| Field | Type |
|---|---|
| `name` | CharField |
| `source_type` | municipal / satellite / survey / gis / other |
| `description` | TextField |
| `uploaded_file` | FileField (`media/sources/...`) |
| `uploaded_at` | DateTimeField |
| `status` | processing / processed / failed |
| `records_imported` / `records_skipped` | PositiveIntegerField |
| `notes` | TextField (import log) |

---

## Project structure

```text
Django proj/
├── manage.py
├── requirements.txt
├── README.md
├── geosync/                  # project settings and root URLs
├── core/
│   ├── models.py             # LandParcel, DataSource
│   ├── forms.py              # parcel, CSV upload, profile/password forms
│   ├── views.py              # dashboard, CRUD, map, sources, reports, settings
│   ├── services.py           # harmonization rules + CSV import validation
│   ├── urls.py
│   ├── admin.py
│   ├── tests.py              # view, CRUD, CSV and harmonization tests
│   └── management/commands/seed_demo.py
├── templates/
│   ├── base.html
│   ├── registration/login.html
│   └── core/                 # dashboard, parcels, map, sources, quality, reports...
├── static/
│   ├── css/app.css
│   ├── js/app.js
│   ├── favicon.svg
│   └── sample_data/sample_land_parcels.csv
└── media/                    # uploaded CSV files (created at runtime)
```

---

## Tests

```bash
python manage.py test
```

The test suite covers authentication, page rendering, search/filtering, CRUD, duplicate-ID validation, verification, harmonization detection and CSV import (including skipped rows and bad headers).

---

## Demo data

The seed command creates:

- 4 data sources (municipal, satellite, survey, GIS)
- 22 land parcels around Pune, India
- A mix of verified, pending and rejected records
- Deliberate quality issues so the harmonization page is meaningful:
  - a duplicate parcel ID pair (`P-1015` / `p 1015`)
  - a record with missing coordinates
  - a record with an invalid latitude
  - a record with zero area
  - a record missing owner/address/land-use/survey fields

---

## Notes & limitations

- This is a **prototype** intended for demonstration and learning. It is not production-hardened.
- Tailwind CSS, Leaflet, Chart.js and Lucide are vendored locally (`static/vendor/`, `static/css/tailwind.css`). Rebuild Tailwind with `npx tailwindcss -i static/css/input.css -o static/css/tailwind.css --minify` after changing templates. Google Fonts and the OpenStreetMap basemap tiles still load from the network.
- SQLite is used for simplicity. Set `DEBUG = False`, a secure `SECRET_KEY`, proper `ALLOWED_HOSTS` and a production database before deploying.
- Uploaded files are stored locally under `media/`; serving media in development is handled by Django.
- Manual parcel entry enforces unique parcel IDs. CSV imports and the demo seed intentionally allow the duplicate-ID scenarios needed to demonstrate harmonization.
- Parcel geometry is represented as a single latitude/longitude point (marker), not full polygon boundaries.
