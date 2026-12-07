# Product

<!-- impeccable:product-schema 1 -->

## Platform

adaptive

## Users

Primary users are privacy-conscious professionals and individuals (legal, financial, healthcare, government, and administrative operators) who handle sensitive, confidential, or proprietary PDF documents and require reliable document operations on desktop (Windows, Linux) and mobile (Android) without risking data leakage or cloud storage exposure.

## Product Purpose

PDF-Ops provides a local-first, privacy-guaranteed desktop and mobile utility suite for converting, editing, organizing, encrypting, and manipulating PDF documents. Success means tasks (such as conversion, password removal, watermark application, and page splitting/merging) complete swiftly and reliably on-device with zero network requests, complete offline autonomy, and predictable, deterministic results.

## Positioning

Unlike cloud-based PDF web services (Smallpdf, iLovePDF, Adobe Acrobat Cloud) that require uploading confidential files to remote servers, and unlike bloated legacy desktop software packed with dark patterns and upsells, PDF-Ops runs 100% locally with a decoupled, high-performance Python/PyMuPDF core engine. It never makes external network calls for core document operations.

## Operating Context

- **Workspaces & Platforms**: Desktop environments (Windows 10/11, Linux distributions via native deb/AppImage) and Android mobile devices (via Flet / Flutter APK).
- **Primary Interaction Model**: Tool-first action wizard: Users pick a dedicated tool action (e.g., Convert to Word, Watermark, Split Pages, Encrypt), select the target file(s), configure focused parameters, and execute the run with real-time progress and immediate file reveal.
- **File System**: Direct local filesystem integration, saving processed documents to a user-configured or dedicated local directory (`~/Documents/PDF-OPS/` or platform equivalent) without intermediate cloud caching.

## Capabilities and Constraints

- **Confirmed Core Capabilities**:
  - Convert: PDF to Word (`pdf2docx`), PDF to Images/DPI presets, Images to PDF, PDF to Excel tables (`pymupdf.find_tables()` to `.xlsx`), and Office document detection.
  - Edit & Geometry: Text/image stamp overlay, opacity & angled watermark engine, 90°/180°/270° rotation, and page cropping margin updates.
  - Merge & Split: Multi-file merge queue, custom range splitting (`1-3, 5, 8-end`), bookmark chapter splitting, and stream compression/deflate.
  - Security: Standard AES-256 encryption, granular permissions (print, copy, edit, comment, forms), and password removal / validation.
  - Visual Page Manager, Offline OCR (Tesseract/on-device), Permanent Redaction & Metadata Sanitizer, Digital Signatures & Rubber Stamps, Interactive AcroForm Filler, Visual/Text Diff Comparison, and Multi-File Batch Automation Pipelines.
- **Technical Constraints**:
  - Python 3.12 + Flet 1.1+ UI framework.
  - PyMuPDF (`pymupdf`), `pypdf`, `pdf2docx`, `openpyxl`, `Pillow`.
  - Zero cloud dependencies / strictly local execution.
  - No code pushes to remote repositories during current stages (`Don't push any code....`).
- **UI Architecture Scope**:
  - Full category-standard studio overhaul in **Operate Mode** (approachable tool-first clarity, high scanability, keyboard shortcuts, uniform Material 3 controls, clean feedback).
  - Adaptive layout: 3-pane rail architecture on desktop (with grouped tool shelves, unified file bar, and toggleable contextual inspector) that adapts cleanly into single-column cards, bottom navigation, full tool drawer, and inspector sheet on Android/compact screens.

## Brand Commitments

- **Name**: PDF-Ops
- **Voice**: Crisp, professional, technical, dependable, transparent utility. No promotional hype, internal framework jargon, or patronizing prose.
- **Standing Category Benchmark**: Sit alongside **Stirling-PDF**, **iLovePDF**, and **Google Material 3** — approachable tool-first cards, instant clarity on both desktop and Android, executed straight as a Modern Slate Utility with zero smuggled quirk.
- **Visual Identity**: Modern Slate Utility (Deep Slate Dark Mode & Crisp Paper Light Mode), Material 3 tonal elevation and control geometry, semantic status accents (Emerald success, Amber warning, Rose destructive, Electric Blue primary, Cyan automation), clean system sans-serif hierarchy with tabular figures for file sizes and page metrics, and consistent Material Symbols iconography.
- **Assets**: Embedded SVG / Material Symbols via Flet, local `icon.ico` and brand assets in `packaging/assets/`.

## Evidence on Hand

- Fully realized and decoupled backend engine in [`pdf_engine.py`](file:///home/muhaimin/Documents/pdf-ops/pdf_ops/core/pdf_engine.py) passing 100% of test suites (112 unit tests in [`tests/`](file:///home/muhaimin/Documents/pdf-ops/tests/)).
- Reactive application state store in [`app_state.py`](file:///home/muhaimin/Documents/pdf-ops/pdf_ops/core/app_state.py).
- Comprehensive phased architecture roadmap in [`WAY Forward.md`](file:///home/muhaimin/Documents/pdf-ops/docs/WAY%20Forward.md).
- Packaging automation specifications for Inno Setup and PyInstaller ([`main.spec`](file:///home/muhaimin/Documents/pdf-ops/packaging/main.spec)).

## Product Principles

1. **Zero Leakage, Absolute Privacy**: Every byte of document data remains on the user's physical machine. No telemetry, no background network calls, and no cloud dependencies.
2. **Operate Mode Precision**: The user has work to get done. Optimize for rapid scanning, obvious primary actions, instant feedback, and zero decorative fluff.
3. **Tool-First Simplicity**: Clear progression: select tool -> provide document -> set parameters -> execute -> access output. Avoid nested multi-screen mazes.
4. **Adaptive Ergonomics**: Desktop provides an expansive, dense 3-pane workspace with keyboard accelerators; Android provides thumb-friendly touch targets, bottom sheets, and single-column clarity without sacrificing power.
5. **Deterministic Fidelity**: Document geometry, fonts, formatting, and permissions must be preserved with exact mathematical coordinates and robust error recovery.
