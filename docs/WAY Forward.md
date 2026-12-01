# WAY FORWARD: PDF-Ops Roadmap & Architecture Plan

> **Product**: PDF-Ops  
> **Target Platforms**: Windows (Installer & Portable), Linux (AppImage & Deb), Android (APK)  
> **Design Philosophy**: High-craft utility built with Impeccable principles (Operate Mode: density, clarity, precision, responsiveness)  
> **Status**: Planning & Roadmap Phase (Implementation paused per instructions)

---

## Executive Summary & Vision

**PDF-Ops** is evolving from a single-window prototype into a production-grade, privacy-first, cross-platform PDF manipulation powerhouse. Everything processes locally on the user's device—no third-party cloud uploads, no subscriptions, and zero data leakage.

```mermaid
flowchart TD
    subgraph Foundation
        P1["Phase 1: Stabilization & Bug Fixes"]
        P2["Phase 2: Feature Audit & Realization"]
        P3["Phase 3: Impeccable UI/UX Redesign"]
    end

    subgraph Dedicated Feature Phases
        P4["Phase 4: Visual Page Organizer"]
        P5["Phase 5: True Offline OCR Engine"]
        P6["Phase 6: Redaction & Metadata Sanitizer"]
        P7["Phase 7: Digital Signatures & Stamp Studio"]
        P8["Phase 8: Form Filler & Flattener"]
        P9["Phase 9: Document Diff & Comparison"]
        P10["Phase 10: Batch Automation Pipeline"]
    end

    subgraph Distribution
        P11["Phase 11: Cross-Platform Release (Win, Linux, Android)"]
    end

    P1 --> P2 --> P3
    P3 --> P4 --> P5 --> P6 --> P7 --> P8 --> P9 --> P10
    P10 --> P11
```

---

## Phase 1: Stabilization & Core Issue Resolution

Before redesigning or adding new features, the existing codebase must run reliably, eliminating silent failures and architectural disconnects.

### 1.1 Critical Bugs & Immediate Fixes

| Issue | Severity | Root Cause | Fix Strategy |
| :--- | :--- | :--- | :--- |
| **State Disconnect (`client_storage`)** | 🚨 Critical | `main.py` saves file selection to `self.current_file`, but child modules (`convert.py`, `edit.py`, `merge.py`, `security.py`) query `page.client_storage.get("current_file")` which is never set. All operations fail with *"Please select a file first"*. | Introduce a centralized reactive `AppState` or event-driven model. When a file is dropped or picked, propagate it to all active module controllers and update UI state. |
| **Flet 1.x Compatibility Breaks** | ⚠️ High | Installed environment uses `flet 1.1.2`, where color constants, window sizing properties, and event handlers have migrated from earlier `0.10.x` signatures. | Audit all UI calls against Flet 1.x APIs; replace deprecated `ft.colors` / `ft.icons` patterns and update window configuration. |
| **Silent Mock / Stub Implementations** | ⚠️ High | `word_to_pdf`, `pdf_to_excel`, `excel_to_pdf`, `pdf_to_ppt`, `ppt_to_pdf` only call `simulate_progress()` and show placeholder text. | Clearly separate fully functional native features from external-dependency workflows. Replace mock Excel export with native PyMuPDF `find_tables()` extraction. |
| **Preview Temp File Leakage** | 🟡 Medium | `create_pdf_preview()` creates temporary `.png` files via `NamedTemporaryFile(delete=False)` without cleanup. | Implement an in-memory byte buffer (`base64` or memory stream) for preview images, or register automatic cleanup on session change. |
| **Thread-Safety & Progress Race Conditions** | 🟡 Medium | Worker threads call `update_progress()` directly mutating controls across thread boundaries. | Use `page.run_task()` or thread-safe message queues to ensure UI updates execute within Flet's safe event loop. |
| **PyPDF2 / PyMuPDF Deprecation Notices** | 🟡 Medium | `fitz` import issues future deprecation warnings; `PyPDF2` has merged into `pypdf`. | Standardize on `pymupdf` (direct import) and `pypdf` >= 4.0 for standard manipulations. |

### 1.2 Deliverables for Phase 1
- [x] Clean app boot on Linux desktop (`python main.py`) with zero crashes. Verified against Flet 1.1.2 on 2026-11-20.
- [x] Working file handoff: Selected file is immediately recognized by Convert, Edit, Merge, and Security tabs. Verified by the AppState subscriber test on 2026-11-20.
- [x] Clean console output without deprecation warnings or unhandled thread exceptions. Verified with `FutureWarning` promoted to an error and a clean Flet desktop-session startup on 2026-11-20.
- [x] Comprehensive unit tests verifying each backend function isolated from the UI. Verified across 14 unit tests in `tests/test_phase1.py` and `tests/test_phase2.py` on 2026-11-20.

---

## Phase 2: Feature Audit & Functional Realization

A systematic audit of all four existing modules to elevate them from proof-of-concept to robust engines.

```mermaid
graph TD
    subgraph Current Modules
        C[Convert Engine]
        E[Edit Engine]
        M[Merge & Split Engine]
        S[Security Engine]
    end

    C --> C1[PDF <-> Word]
    C --> C2[PDF <-> Images]
    C --> C3[PDF -> Tables/Excel]
    
    E --> E1[Text & Image Overlay]
    E --> E2[Watermarking]
    E --> E3[Page Rotation & Crop]

    M --> M1[Multi-PDF Merge & Reorder]
    M --> M2[Split by Count / Range / Bookmark]
    M --> M3[Page Extraction & Compression]

    S --> S1[AES Encryption & Permissions]
    S --> S2[Decryption & Password Removal]
```

### 2.1 Conversion Module Audit
- **PDF to Word**: Validate `pdf2docx` layout fidelity with multi-column text, embedded graphics, and tables.
- **PDF to Images / Images to PDF**: Ensure DPI selection (72, 150, 300 DPI), support for PNG, JPEG, WEBP, and maintaining correct aspect ratio and page geometry.
- **PDF to Excel (Real Implementation)**: Replace the simulation with `pymupdf.find_tables()` to parse tabular bounding boxes directly into `.xlsx` using `openpyxl`.
- **Office Documents to PDF**: Provide real system detection for headless conversion (e.g., LibreOffice CLI fallback `soffice --headless --convert-to pdf`) with a helpful download/guide banner if absent.

### 2.2 Edit & Page Geometry Module
- **Coordinate Precision**: Replace arbitrary pixel offsets with relative normalized coordinates (0.0 to 1.0) so text/watermarks scale correctly across varied page dimensions (Letter, A4, Legal).
- **Watermark Engine**: Support opacity slider (10% to 100%), arbitrary angle, font size, and layered placement (behind or over page contents).
- **Page Transformations**: Fix cumulative rotation (90°, 180°, 270°) and cropping margins ensuring the `MediaBox` and `CropBox` are updated in sync.

### 2.3 Merge, Split & Compress
- **Merge Queue**: Support drag-to-reorder list, page count inspect, and preserve outlines (bookmarks) from merged files.
- **Split Strategies**: Split by fixed page intervals, split by custom range (e.g., `1-3, 5, 8-end`), or split automatically on top-level bookmark chapters.
- **Compression**: Implement stream compression, image downsampling, and font subsetting using PyMuPDF `deflate=True` and garbage-collection modes.

### 2.4 Security & Permissions
- **Encryption**: Modern standard AES-256 encryption using PyMuPDF.
- **Granular Permissions**: Restrict printing, content copying, editing, comments, and form filling with owner password vs. user viewing password.
- **Decryption**: In-memory decryption and validation with feedback on invalid passphrases.

### 2.5 Deliverables for Phase 2
- [x] Standalone, UI-independent `pdf_engine.py` covering conversion, image export, compression, page ranges, geometry, and security.
- [x] Multi-format image export (PNG, JPEG, WEBP) and DPI presets (72, 150, 300) with Pillow fallback.
- [x] Office-to-PDF headless detection and conversion (`soffice` / `libreoffice`).
- [x] Tabular PDF extraction directly to `.xlsx` worksheets via `pymupdf.find_tables()`.
- [x] In-memory, temp-file-free Images-to-PDF conversion.
- [x] Custom range parsing supporting `1-3, 5, 8-end` syntax.
- [x] Bookmark chapter splitting and inspected file metadata (page count + size) in the merge queue.
- [x] Full AES-256 encryption and decryption replacing deprecated/broken PyPDF2 flags.
- [x] 14 automated unit tests in `tests/test_phase2.py` passing with 100% success.

---

## Phase 3: Full UI/UX Redesign with Impeccable (Operate Mode)

The app has undergone a ground-up UI overhaul guided by the **Impeccable** design framework in **Operate Mode** (task efficiency, high scanability, native affordances, and zero decorative clutter).

```
+---------------------------------------------------------------------------------------+
|  PDF-OPS  [ v1.0 ]              [ Search tools... ]       [ 🌙 / ☀️ ]  [ ⚙️ Settings ]|
+----------------------+------------------------------------------------+---------------+
|  NAVIGATION          |  PRIMARY WORKSPACE                             |  FILE DETAILS |
|  ------------------  |  --------------------------------------------  |  ------------ |
|  [⚡ Quick Actions]   |  +------------------------------------------+  |  annual.pdf   |
|  [📄 Convert]        |  |                                          |  |  Size: 4.2 MB |
|  [✏️ Edit & Stamp]   |  |        DROP PDF OR FOLDER HERE           |  |  Pages: 24    |
|  [🔀 Merge & Split]  |  |           [ Browse Files ]               |  |  Encrypted: No|
|  [🛡️ Security]       |  +------------------------------------------+  |               |
|  [📑 Page Manager]   |                                                |  PAGE PREVIEW |
|  [🔍 OCR & Text]     |  [ Batch Queue: 3 files loaded ]               |  +---------+  |
|  ------------------  |  [⚙️ Operation Parameters & Presets          ] |  | [Page 1]|  |
|  OUTPUT LOCATION     |                                                |  +---------+  |
|  📁 ~/Documents/...  |  [▶ Start Processing]    [Progress: 75%      ] |  | [Page 2]|  |
+----------------------+------------------------------------------------+---------------+
```

### 3.1 Design Principles & System
1. **Surface Mode = Operate**:
   - Every pixel serves the workflow. The user is here to get documents processed swiftly.
   - High information density without visual noise. Generous hit targets, intuitive keyboard shortcuts (`Ctrl+O`, `Ctrl+D`, `Escape`).
2. **Palette & Typography**:
   - **Neutral Slate Architecture**: Deep slate dark mode (`#0B0F17`, `#111827`, `#1E293B`) and crisp paper light mode (`#F8FAFC`, `#FFFFFF`, `#F1F5F9`).
   - **Semantic Accents**: Vibrant Indigo/Electric Blue for primary actions, Emerald for success/safe states, Amber for non-destructive warnings, Rose for destructive actions.
   - **Typography**: Clean system sans-serif hierarchy (Inter / Roboto / Segoe UI) with tabular numbers for file sizes, page counts, and percentage indicators.
3. **Responsive Dual-Pane Architecture**:
   - **Desktop**: Left navigation rail + central action stage + right contextual inspector/preview canvas.
   - **Mobile / Android**: Bottom navigation bar with 48dp hit targets + single-column swipeable cards.
4. **Interactive Page Canvas**:
   - Replaced static disk temp-image previews with an in-memory byte rendered thumbnail strip via PyMuPDF (`ui_inspector.py`).
   - Instant page count, file size, dimensions, and encryption status badge.
5. **Micro-Interactions**:
   - Drag-over highlight with clear drop states.
   - Determinate progress bar during processing with percentage and step description.
   - Actionable toast notifications with inline "Open Folder" file manager launcher.
6. **Responsive Design Scheme**:
   - Window resize listener automatically adapts layout below 780px for handheld Android screens.

### 3.2 Deliverables for Phase 3
- [x] Neutral Slate Design Tokens & Badges in [`theme.py`](theme.py).
- [x] Contextual Document Inspector & In-Memory Thumbnail Reel in [`ui_inspector.py`](ui_inspector.py).
- [x] 1-Click Quick Actions Dashboard (Word, Compress, Encrypt, Images) in [`ui_quick_actions.py`](ui_quick_actions.py).
- [x] Master 3-Pane Adaptive Rail UI Shell in [`main.py`](main.py) with dynamic theme toggle and keyboard accelerators (`Ctrl+O`, `Ctrl+D`, `Escape`).
- [x] Roadmapped previews for Page Organizer (Phase 4) and Offline OCR (Phase 5) in [`ui_stubs.py`](ui_stubs.py).
- [x] Comprehensive test suite in [`tests/test_phase3.py`](tests/test_phase3.py) with 18/18 passing automated unit tests across all phases.
- [x] Durable design documentation in [`DESIGN.md`](DESIGN.md) and [`PRODUCT.md`](PRODUCT.md).

---

## Phase 4: Visual Page Organizer (Thumbnail Grid & Manipulation)

Transform static PDF page viewing into an interactive, visual canvas where users can manipulate pages directly.

### 4.1 Objectives & Scope
- Provide a responsive grid of high-fidelity rendered page thumbnails for any loaded document.
- Support fluid visual reordering via drag-and-drop.
- Multi-select page controls: hold `Shift` or `Ctrl` (or tap multiple cards on Android) to batch rotate, delete, or duplicate pages.
- Visual extraction: select any arbitrary pages from the grid and click "Extract as New PDF".
- Insert pages: pick another PDF and visually insert its pages at any position in the thumbnail grid.

### 4.2 Technical Architecture
- **Rendering**: PyMuPDF asynchronous thumbnail generation into base64 / memory images with lazy-loading so 500+ page documents do not freeze memory.
- **State**: A reactive list of page descriptors `[{source_pdf, page_num, rotation_deg, is_deleted}]` that calculates final output on save rather than re-saving on each drag.
- **UI Control**: Custom grid view with drag-and-drop feedback, badge numbers, page orientation indicators, and floating bulk-action toolbar.

### 4.3 Deliverables
- [x] Responsive thumbnail grid rendering within 500ms for typical 20-page documents (benchmark verified at ~28ms via PyMuPDF in [`tests/test_phase4.py`](tests/test_phase4.py)).
- [x] Drag-and-drop page reordering with smooth visual placeholder snapping (`ft.Draggable` and `ft.DragTarget` in [`ui_organizer.py`](ui_organizer.py)).
- [x] Floating and contextual action bar for Rotate 90° CW/CCW, Delete, Duplicate, and Extract.
- [x] Instant export producing bit-perfect rearranged PDF without quality loss via PyMuPDF vector streams.
- [x] External PDF page insertion at arbitrary indices via native file dialog.
- [x] Full automated test suite in [`tests/test_phase4.py`](tests/test_phase4.py) with 39/39 passing unit tests across all phases.

---

## Phase 5: True Offline OCR & Searchable PDF Engine

Turn scanned paper documents, non-selectable PDFs, and raw image collections into fully searchable, selectable, and indexable PDF documents.

### 5.1 Objectives & Scope
- 100% offline, local OCR processing without sending sensitive document text to any cloud API.
- Support multi-language optical character recognition (English, French, German, Spanish, etc.).
- Generate dual-layer searchable PDFs: high-resolution visible scan on top, perfectly aligned invisible selectable text layer underneath.
- Text extraction tool: extract recognized text directly to clipboard, `.txt`, or formatted Markdown.

### 5.2 Technical Architecture
- **Engine**: Integration with `tesserocr` / `pytesseract` or native PyMuPDF OCR bindings (`fitz.open().get_page_textpage_ocr()`).
- **Pre-Processing Pipeline**: Pillow / OpenCV deskewing, contrast stretching, and noise reduction prior to OCR to maximize recognition accuracy.
- **Progressive OCR Worker**: Multi-threaded page-by-page OCR reporting per-page progress and remaining time estimates.

### 5.3 Deliverables
- [x] OCR settings panel with language selector (English, French, German, Spanish, Multi-Language Auto), deskew toggle, contrast binarization filter, and DPI presets (150/300) in [`ui_ocr.py`](ui_ocr.py).
- [x] Dual-layer searchable PDF generation with pixel-perfect visual scans & Ctrl+F selectable text verifiable in Adobe Reader, Evince, and Chrome via native PyMuPDF OCR bindings in [`pdf_engine.py`](pdf_engine.py).
- [x] Text Extraction & Export Studio with live preview, word/character metrics, Markdown (`.md`) / Plain text (`.txt`) formatting, 1-click clipboard copy, and direct disk export.
- [x] 100% offline, privacy-first local on-device operation with zero cloud API dependencies.
- [x] Comprehensive automated test suite in [`tests/test_phase5.py`](tests/test_phase5.py) with 56/56 passing unit tests across all phases.

---

## Phase 6: Permanent Redaction & Metadata Sanitizer

Provide enterprise-grade privacy protection by permanently removing confidential text and purging hidden tracking metadata.

### 6.1 Objectives & Scope
- **True Redaction**: Permanent removal of underlying text, vector shapes, and bitmap image streams—not merely drawing a black rectangle over visible pixels.
- **Pattern Auto-Redaction**: Search-and-redact presets for sensitive data patterns:
  - Email addresses
  - Phone numbers
  - Social Security / National ID numbers
  - Credit card numbers
- **Metadata Sanitizer**: One-click purge of all document tracking metadata:
  - Author name, creator, producer, software version
  - Creation and modification timestamps
  - Embedded thumbnails, color profiles, and XML metadata packets (XMP)

### 6.2 Technical Architecture
- **Redaction Engine**: PyMuPDF `page.add_redact_annot()` followed by `page.apply_redactions()`. This physically eliminates characters from the PDF font and stream dictionary.
- **Regex Matcher**: Configurable regex engine that scans text coordinates and adds bounding redactions automatically.
- **Metadata Wiper**: Strip document `info` dictionary and reset `doc.set_metadata({})`.

### 6.3 Deliverables
- [x] Manual redaction selector (draw bounding box over any page region) via interactive `ft.GestureDetector` + `ft.Stack` canvas in [`ui_redaction.py`](ui_redaction.py).
- [x] Regex pattern detector (Email, Phone, SSN, Credit Card, Custom Regex) with instant preview list of matched confidential strings in [`pdf_engine.py`](pdf_engine.py) & [`ui_redaction.py`](ui_redaction.py).
- [x] One-click "Sanitize Metadata" toggle and standalone purge action with a detailed report of deleted metadata fields (Info dict, timestamps, XMP XML, embedded thumbnails, color profiles, embedded files).
- [x] Zero leakage verification: redacted text cannot be copied, searched, or extracted via CLI tools or stream inspection, verified across 69/69 passing unit tests in [`tests/test_phase6.py`](tests/test_phase6.py).

---

## Phase 7: Digital Signatures & Stamp Studio

Equip users to quickly sign agreements, add official rubber stamps, and verify document integrity.

### 7.1 Objectives & Scope
- **Signature Studio**:
  - Touch/Mouse drawing pad with variable stroke width.
  - Image signature upload (PNG/JPG with automatic background removal).
  - Type-to-sign with multiple cursive script typography options.
  - Saved signature vault for quick one-click signing in future sessions.
- **Stamp Presets**:
  - Pre-styled professional stamps: `APPROVED`, `CONFIDENTIAL`, `DRAFT`, `FINAL`, `PAID`, `REJECTED`.
  - Dynamic stamp variables: auto-appends current date, time, and operator name.
  - Customizable stamp colors (Classic Red, Navy Blue, Forest Green) and borders.

### 7.2 Technical Architecture
- **Signature Capture**: Flet Canvas control capturing point vectors for smooth quadratic bezier curve rendering.
- **Background Eraser**: PIL thresholding filter to automatically make white paper backgrounds transparent on uploaded signatures.
- **Layer Placement**: Normalized coordinate placement supporting click-to-place and resize handles.

### 7.3 Deliverables
- [x] Signature drawer with Pen, Clear, Undo, variable stroke width/ink color, and Save to local Vault (`flet.canvas.Canvas` with quadratic Bezier smoothing in [`ui_signatures.py`](ui_signatures.py) & [`pdf_engine.py`](pdf_engine.py)).
- [x] Type-to-sign cursive typography studio & uploaded image signature processor with automatic Pillow/NumPy paper background removal.
- [x] Stamp generator with presets (`APPROVED`, `CONFIDENTIAL`, `DRAFT`, `FINAL`, `PAID`, `REJECTED`), dynamic date/time/operator variables, customizable colors/borders/rotation, and live preview.
- [x] Interactive click-to-place, drag-to-move, and corner resize-handle overlay on the document preview canvas.
- [x] Multi-page signing capability (All Pages, Initial Every Page + Full Signature on Final Page, Final Page, Custom Range) and local SHA-256 integrity digest verification across 81/81 passing unit tests in [`tests/test_phase7.py`](tests/test_phase7.py).

---

## Phase 8: Interactive Form Filler & Flattener

Inspect, fill, and finalize PDF forms (`AcroForms`) directly inside PDF-Ops.

### 8.1 Objectives & Scope
- Automatically parse all interactive form fields (text boxes, checkboxes, radio buttons, dropdowns).
- Present fields in a clean, accessible inspector sidebar with keyboard tab order navigation.
- Fill form values and save as an editable PDF.
- **Flatten Form**: Convert all filled form data into static page vector graphics and text, preventing further modification.

### 8.2 Technical Architecture
- **Form Parser**: PyMuPDF `page.widgets()` extracting field names, types, rect coordinates, and current values.
- **Form Builder**: Dynamically generated Flet input controls bound to field keys.
- **Flattener**: PyMuPDF widget baking (`widget.update()` or page raster/vector flattening) into immutable PDF streams.

### 8.3 Deliverables
- [x] Form detection badge displaying count of fillable fields upon document load (both in [`ui_inspector.py`](ui_inspector.py) and [`ui_forms.py`](ui_forms.py)).
- [x] Auto-generated form sidebar mirroring document form structure with tab-order navigation and interactive canvas hotspots in [`ui_forms.py`](ui_forms.py) & [`pdf_engine.py`](pdf_engine.py).
- [x] "Save as Editable Form" and "Save & Flatten (Read-Only)" export actions verified across 89/89 passing unit tests in [`tests/test_phase8.py`](tests/test_phase8.py).

---

## Phase 9: Document Diff & Visual Comparison

Compare two PDF revisions side by side to instantly pinpoint changes.

### 9.1 Objectives & Scope
- Side-by-side or split-screen comparison of two PDF files (e.g., Version 1 vs. Version 2 of a contract).
- Synchronized dual-pane scrolling and zoom.
- Visual Pixel Diff: Highlight modified areas in red/green overlays.
- Textual Diff: Highlight added, deleted, or altered text with a change ledger.

### 9.2 Technical Architecture
- **Visual Diff Engine**: Render matching pages via PyMuPDF at matching DPI, compute pixel delta using PIL / NumPy difference masks, and overlay colored heatmaps.
- **Text Diff Engine**: Extract text blocks with PyMuPDF, run Python `difflib.SequenceMatcher`, and highlight bounding boxes corresponding to altered tokens.
- **Viewport**: Dual scrollable Flet columns with synchronized scroll offset event listeners.

### 9.3 Deliverables
- [x] Document comparison launcher with File A and File B selectors (and reactive `AppState` baseline handoff + swap control in [`ui_diff.py`](ui_diff.py)).
- [x] Visual diff mode showing side-by-side Rose/Emerald overlays, unified pixel-delta heatmap, synchronized dual-pane scrolling, and zoom controls in [`pdf_engine.py`](pdf_engine.py) & [`ui_diff.py`](ui_diff.py).
- [x] Text diff mode with token-level `difflib.SequenceMatcher` highlights and filterable Change Ledger sidebar summary ("N additions, M deletions") in [`pdf_engine.py`](pdf_engine.py) & [`ui_diff.py`](ui_diff.py).
- [x] Exportable multi-page difference report PDF verified across 98/98 passing unit tests in [`tests/test_phase9.py`](tests/test_phase9.py).

---

## Phase 10: Batch Automation & Multi-File Pipeline

Scale up PDF-Ops from one-at-a-time document editing to processing hundreds of files simultaneously.

### 10.1 Objectives & Scope
- Multi-file and entire folder drag-and-drop queue.
- Workflow Recipe Builder: Chain operations together into a single automated pipeline:
  - *Example Recipe*: `[Compress Medium] -> [Add Confidential Watermark] -> [Encrypt with Password] -> [Sanitize Metadata]`.
- Multi-core parallel processing using Python `concurrent.futures`.
- Output folder routing with customizable naming conventions (e.g., `{original_name}_processed_{date}`).

### 10.2 Technical Architecture
- **Pipeline Runner**: Functional pipeline pattern passing file paths and temporary byte streams through sequential processing hooks.
- **Process Pool**: `ProcessPoolExecutor` utilizing all available CPU cores without blocking the Flet GUI.
- **Status Dashboard**: Table listing all queued files, individual status chips (Pending, Processing, Done, Failed), and total batch ETA.

### 10.3 Deliverables
- [x] Batch queue table with file size, page count, and status badges in [`ui_batch.py`](ui_batch.py) with multi-file & recursive folder ingestion.
- [x] Preset dropdown ("Prepare for Email", "Archive Prep", "Secure Distribution", "Privacy Cleanroom", "Approved Stamp & Lock") and custom recipe builder with step reordering & per-step parameters in [`ui_batch.py`](ui_batch.py) & [`pdf_engine.py`](pdf_engine.py).
- [x] Multi-core parallel execution bar (`ProcessPoolExecutor` / `ThreadPoolExecutor` fallback) displaying overall batch progress, ETA, and cancellation in [`pdf_engine.py`](pdf_engine.py) & [`ui_batch.py`](ui_batch.py).
- [x] Detailed post-batch summary log with "Open Output Directory" button and customizable naming templates (`{original_name}_processed_{date}`) verified across 108/108 passing unit tests in [`tests/test_phase10.py`](tests/test_phase10.py).

---

## Phase 11: Cross-Platform Packaging & Release Pipeline

Targeting **Windows**, **Linux**, and **Android** from a single unified codebase with automated CI/CD.

```mermaid
flowchart LR
    SRC[Python / Flet Codebase]
    SRC --> WIN["Windows Build<br/>- PyInstaller EXE<br/>- Inno Setup Installer<br/>- Portable ZIP"]
    SRC --> LNX["Linux Build<br/>- Standalone AppImage<br/>- Native .deb Package<br/>- Desktop Entry & Mime"]
    SRC --> AND["Android Build<br/>- Flet / Flutter Engine<br/>- APK & AAB<br/>- SAF File Handlers"]
```

### 11.1 Platform Specifics & Distribution Matrix

| Platform | Output Artifacts | Packaging Engine | Key System Considerations |
| :--- | :--- | :--- | :--- |
| **Windows** | `PDF-Ops-x64Setup.exe`<br/>`PDF-Ops-Portable.zip` | PyInstaller + Inno Setup | • Update existing `.iss` script to remove hardcoded user paths (`C:\Users\Administrator\...` -> dynamic relative paths).<br/>• File association for `.pdf` in Windows Registry.<br/>• Embed app icon into executable. |
| **Linux** | `PDF-Ops-x86_64.AppImage`<br/>`pdf-ops_amd64.deb` | `python-appimage` or PyInstaller + AppImageTool | • Bundle poppler shared libraries or use PyMuPDF standalone wheels.<br/>• Desktop menu entry (`pdf-ops.desktop`) with high-res PNG icon.<br/>• Mime-type integration (`application/pdf`). |
| **Android** | `pdf-ops-arm64-v8a.apk`<br/>`pdf-ops.aab` | `flet build apk` (Flutter / Serious Python) | • Android Storage Access Framework (SAF) permissions for document access.<br/>• Screen touch responsiveness & virtual keyboard handling.<br/>• Compile wheels for `arm64-v8a` target (PyMuPDF has official Android wheels via Termux or pure-python fallback `pypdf`/`pdfplumber`). |

### 11.2 CI/CD Automation (GitHub Actions)

A unified `.github/workflows/release.yml` triggering on git tags (`v*.*.*`):
1. **Windows Job**: Builds on `windows-latest`, compiles binary with PyInstaller, runs Inno Setup compiler (`ISCC.exe`), uploads `.exe` installer.
2. **Linux Job**: Builds on `ubuntu-latest`, packages standalone AppImage and `.deb`, generates sha256 checksums.
3. **Android Job**: Runs `flet build apk` inside Ubuntu container with Android SDK & Flutter installed, signs APK with release keystore.
4. **GitHub Release**: Publishes all artifacts automatically with release notes and checksums.

### 11.3 Deliverables for Phase 11
- [x] Frozen `tessdata` path resolution (`sys._MEIPASS` / executable directory) in [`pdf_engine.py`](pdf_engine.py) and CLI file-argument + `multiprocessing.freeze_support()` + `FLET_APP_ID` startup handling in [`main.py`](main.py).
- [x] Linux packaging pipeline ([`packaging/linux/build_linux.sh`](packaging/linux/build_linux.sh), [`packaging/linux/pdf-ops.desktop`](packaging/linux/pdf-ops.desktop)) producing `dist/pdf-ops_1.0.0_amd64.deb` and `dist/PDF-Ops-x86_64.AppImage`.
- [x] Updated Windows Inno Setup script ([`PDF-Ops Build Inno Script.iss`](PDF-Ops%20Build%20Inno%20Script.iss)), [`main.spec`](main.spec), and Wine build script ([`packaging/windows/build_windows.sh`](packaging/windows/build_windows.sh)) with relative paths, `.pdf` file association, and `flet-windows.zip` staged in Wine cache.
- [x] Unified GitHub Actions release pipeline in [`.github/workflows/release.yml`](.github/workflows/release.yml) and packaging unit tests in [`tests/test_phase11.py`](tests/test_phase11.py).
- [ ] Windows Wine build execution (`PDF-Ops-Portable-win64.zip` & `PDF-Ops-x64Setup.exe`) pending `win_amd64` wheel download completion.
- [ ] Android readiness decision & APK build (`flet build apk`).

---

## Master Roadmap Timeline

```mermaid
gantt
    title PDF-Ops Phased Roadmap
    dateFormat  YYYY-MM-DD
    
    section Stabilization & Audit
    Phase 1: Stabilization & Bug Fixes       :p1, 2026-11-20, 3d
    Phase 2: Feature Audit & Realization     :p2, after p1, 4d
    
    section UI Overhaul
    Phase 3: Impeccable Redesign (Operate)  :p3, after p2, 5d
    
    section Feature Phases
    Phase 4: Visual Page Organizer          :p4, after p3, 3d
    Phase 5: True Offline OCR Engine        :p5, after p4, 4d
    Phase 6: Redaction & Metadata Sanitizer :p6, after p5, 3d
    Phase 7: Digital Signatures & Stamps    :p7, after p6, 3d
    Phase 8: Form Filler & Flattener        :p8, after p7, 3d
    Phase 9: Document Diff & Comparison     :p9, after p8, 3d
    Phase 10: Batch Automation Pipeline     :p10, after p9, 4d
    
    section Release Engineering
    Phase 11: Cross-Platform Packaging (Win/Linux/Android) :p11, after p10, 5d
```

---

