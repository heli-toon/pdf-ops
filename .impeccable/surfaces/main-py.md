---
version: 1
slug: "main-py"
primary_target: "main.py"
related_targets: []
---

# Surface Brief: PDF-Ops Studio Shell (`main.py` & `pdf_ops/ui/*`)

- **Scope**: Whole studio — adaptive application shell (`main.py`), design tokens & shared primitives (`pdf_ops/core/theme.py`, `pdf_ops/core/utils.py`), contextual `DocumentInspector`, and all 12 tool workspaces (`quick_actions`, `convert`, `edit`, `merge`, `security`, `organizer`, `ocr`, `redaction`, `signatures`, `forms`, `diff`, `batch`).
- **Visitor Mode**: Operate (code-led).
- **Audience & Job**: Privacy-conscious professionals and everyday operators handling sensitive PDFs locally on desktop (Linux/Windows) and Android.
- **Category Benchmark**: Stirling-PDF, iLovePDF, and Google Material 3.
- **Constraints**: Python 3.12 + Flet 1.1.2; 100% offline/local execution; full parity across Desktop (>=780px) and Android/Compact (<780px); preserve all existing `pdf_engine` behaviors and unit test contracts.

## Direction contract

- **THESIS**: Deliver an approachable, ultra-clear Modern Slate Utility studio where all 12 local PDF tools feel unified under one Material 3 component grammar—refusing the fragmented legacy screens, unreachable mobile tools, emoji-decorated headers, and internal framework jargon of the prior build.
- **OWN-WORLD**: Deep Slate Dark Mode (`#0B0F17` canvas, `#111827` surface rails, `#1E293B` cards, `#334155` hairline dividers) and Crisp Paper Light Mode (`#F8FAFC` canvas, `#FFFFFF` pure cards, `#F1F5F9` secondary controls, `#CBD5E1` hairlines), paired with Electric Blue (`#3B82F6` / `#2563EB`) strictly for primary actions and active navigation, plus Emerald, Amber, Rose, and Cyan semantic states; unified Material Symbols (`ft.Icons`) and clean sans-serif hierarchy with tabular monospace metrics.
- **STORY**: Upon opening PDF-Ops, the operator sees a calm, trustworthy local workspace, immediately understands how to load a document (clicking anywhere on the top Document Bar or pressing `Ctrl+O`), navigates effortlessly across four logical tool shelves on both desktop and mobile, inspects live document properties and page thumbnails, and executes deterministic transformations with docked real-time progress feedback.
- **FIRST VIEWPORT**: Desktop (>=780px) presents a 3-pane adaptive workspace: left 232px grouped rail (`Workspace`, `Transform & Compose`, `Extract & Inspect`, `Protect & Automate`) with active tonal pill, output folder shortcut, and local-privacy badge; center flex stage topped by the interactive Active Document Bar, unified tool `page_header`, Quick Actions 2x2 approachable preset grid + tool launcher directory, and a docked execution progress bar; right 300px toggleable Document Inspector with tabular metadata and page thumbnails. Compact (<780px) collapses into a Material 3 top bar (drawer trigger for all 12 tools + Inspector sheet toggle + theme switch), single-column responsive cards (`>=48dp` targets), and a 5-slot bottom `NavigationBar`.
- **FORM**: Modern Slate Utility (Category Standard / Canon chosen intentionally alongside Stirling-PDF, iLovePDF, and Google Material 3); `seed:c7aef0322f468d39`.
- **FINISH**: unreviewed and undocumented is unfinished; this build ends with the finish review, the verdict, DESIGN.md, and every shipping raster carrying its provenance
