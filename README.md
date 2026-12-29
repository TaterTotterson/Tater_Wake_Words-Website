# Tater Wake Words Website

[![Tater Wake Words: browse or request a wake word](https://img.shields.io/badge/Tater%20Wake%20Words-Browse%20and%20Request-F28C28?style=for-the-badge&logo=googlechrome&logoColor=white)](https://taterwakewords.com/)

The Catalog First site for **taterwakewords.com**. It brings the published wake-word catalog, community training requests, Apple Silicon, NVIDIA Docker, and AMD Docker trainers, and compatibility guides into one place.

## Build and preview

Use Python 3.9 or newer. No package installation is needed.

    python3 scripts/build_wiki.py
    python3 -m http.server 8781 --bind 127.0.0.1 --directory public_html

Open http://127.0.0.1:8781. Serve or deploy the contents of `public_html/` as a static website.

## Data sources

- The public [Tater Wake Words manifest](https://github.com/TaterTotterson/Tater-Wake-Words/blob/main/wake_word_manifest.json) provides phrases and their install links. The builder groups normalized names into one catalog row and keeps the published packages newest first. The selected setup and language determine which version is recommended. The detail page keeps older versions available and shows separate links for wake bundles and ESPHome manifests.
- The [public request issues](https://github.com/TaterTotterson/Tater-Wake-Words/issues) provide the request tracker. It reads all open requests and recent closed requests. The trainer’s labels determine **In progress**, **Available**, and **Needs attention**; an unprocessed open request is **Queued**. The tracker displays its snapshot time and does not estimate training percentages. The site does not collect recordings or expose trainer logs.
- The browser reads catalog and request snapshots from this website. When the selected version links to a training quality report, the browser reads that public report from GitHub. It does not need GitHub credentials. If a snapshot refresh fails, the previous snapshot is retained with its original timestamp.

Run the build periodically on the website host (for example, every 15 minutes) to refresh the published data. If needed for rate limits, supply a read-only token through the host’s `TATER_WAKE_GITHUB_TOKEN` environment variable. Do not commit credentials.

To rebuild the HTML without refreshing the existing snapshots:

    python3 scripts/build_wiki.py --offline

To use a local copy of the upstream manifest when building:

    python3 scripts/build_wiki.py --catalog-file ../Tater-Wake-Words/wake_word_manifest.json

## Layout and checks

- `templates/` — shared layout and page copy
- `public_html/assets/` — styles, browser code, and branding
- `public_html/data/` — generated catalog and request snapshots
- `scripts/build_wiki.py` — generator and data refresh

    python3 -m unittest discover -s tests -v
    node --check public_html/assets/site.js
