# PDF-Ops

Offline, privacy-first PDF studio built with Python, Flet, and PyMuPDF.

## Project Structure

```text
pdf-ops/
├── main.py                      # Application entry point
├── pdf_ops/
│   ├── core/                    # PDF engine, app state, theme, utilities
│   └── ui/                      # Flet views and tool workspaces
├── tessdata/                    # Bundled Tesseract OCR models (eng, deu, fra, spa)
├── packaging/
│   ├── assets/                  # App icons (.ico and .png)
│   ├── linux/                   # Linux .deb + AppImage build script & .desktop entry
│   ├── windows/                 # Windows cross-build script & Inno Setup script
│   └── main.spec                # PyInstaller reference spec
├── docs/                        # Architecture, product, and roadmap docs
├── tests/                       # Phase 1–11 unit and integration tests
├── requirements.txt
└── LICENSE.txt
```

## Local Development

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python main.py
```

## Running Tests

```bash
python -m unittest discover -s tests -p "test_phase*.py"
```

## Packaging & Releases

- **Automated CI Release**: Push a `v*.*.*` tag (for example `v1.0.1`) to trigger [.github/workflows/release.yml](.github/workflows/release.yml), which runs tests, builds Windows (`PDF-Ops-x64Setup.exe`, `PDF-Ops-Portable-win64.zip`), Linux (`pdf-ops_<ver>_amd64.deb`, `PDF-Ops-x86_64.AppImage`), and Android (`*.apk`), and publishes the GitHub Release with `SHA256SUMS.txt`.
- **Local Linux Build**: `VERSION=1.0.0 bash packaging/linux/build_linux.sh`
- **Local Windows Build (via Wine)**: `VERSION=1.0.0 bash packaging/windows/build_windows.sh`
