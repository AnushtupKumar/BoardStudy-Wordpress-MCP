# BoardStudy WordPress Automation Suite

A production-grade Python automation suite for converting educational PDFs (NCERT Notes, Solutions, Previous Year Question Papers) into SEO-optimized, draft-safe WordPress posts and WooCommerce digital products on **BoardStudy** (`boardstudy.in`).

---

## Features

- **Unified One-Shot Pipeline (`./boardstudy pipeline`):** Runs PDF rendering → HD banner generation → optional concurrent upload + FileBird folder assignment → Gutenberg payload build → quality audit in one command (with `--dry-run` and `--json`).
- **Parallel PDF-to-WebP Converter:** Renders pages concurrently with caching, flyer/ad detection, and `--skip-first` / `--no-skip-first` overrides.
- **Shared WP/WC/FileBird Client (`scripts/wp_client.py`):** Scoped IPv6 preference for `boardstudy.in`, retries with exponential backoff, `.env` loading, and FileBird folder assignment.
- **Branded Featured Banner Generator:** Generates 1200×675 HD banners with zero grid lines (`aurora`, `studio`, `royal`).
- **Authentic Human Voice Engine:** Single-source-of-truth intro & excerpt templates across all 7 site categories (`scripts/templates.py`).
- **Gutenberg Math & Formula Builder:** HTML-escaped MathML/KaTeX `wp:math` blocks plus raw-LaTeX collision detection (`scripts/math_builder.py`).
- **Spectra Gallery Compiler:** Dynamic MIME detection and uploaded-ID validation (`scripts/gallery_builder.py`).
- **Strict Post Quality & Anti-AI Audit Engine:** Scores 0–100, flags blockers (status, slug, intro count, AI phrasing, placeholders, missing alt, math/LaTeX errors), supports `--json`, and exits non-zero on failure.
- **WooCommerce Digital Products Engine:** Catalog scanner, 1050×1050 covers, exam-aware descriptions (JEE/NEET/CBSE), protected `woocommerce_uploads/` download URLs vs public `demos/` links, CSV/ZIP builders, and REST publishing with slugs.
- **Automated Unit Tests (`tests/`):** Verifies template routing, product disambiguation, math escaping, manifest round-tripping, and audit gates.

---

## Quickstart

### 1. Setup Virtual Environment (No `.env` needed with MCP)
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
# Optional: only copy .env.example -> .env if running direct REST commands without WordPress MCP.
# cp .env.example .env
```

### 2. Unified CLI (`./boardstudy`)
```bash
# End-to-end MCP-ready run (PDF -> WebP -> Banner -> Contact Sheet -> MCP Plan -> Build -> Audit)
./boardstudy pipeline "notes.pdf" \
  --title "NCERT Class 11 Chemistry Chapter 5 Thermodynamics Notes" \
  --grade "Class 11" --subject "Chemistry" --chapter-num 5 --chapter "Thermodynamics" \
  --emit-mcp --json

# Batch entire subject (CSV/YAML or folder; auto-links prev/next chapters)
./boardstudy batch --dir "path/to/chapters" --grade "Class 11" --subject "Chemistry" --emit-mcp

# Extract draft metadata / topics / candidate formulas from PDF
./boardstudy extract "notes.pdf" --json

# Sync local caches directly from MCP JSON responses (zero .env needed)
./boardstudy sync folders --from-json folders.json
./boardstudy sync products --from-json products.json
./boardstudy sync posts --from-json posts.json

# Individual steps
./boardstudy process "notes.pdf" --title "Post Title" --workers 4 --contact-sheet
./boardstudy preview --manifest "processed_slug/manifest.json" --banner "processed_slug/featured_banner.webp"
./boardstudy banner --grade "Class 11" --subject "Chemistry" --chapter "Thermodynamics" --style aurora --output banner.webp
./boardstudy template --category "Notes (CBSE)" --grade "Class 11" --subject "Chemistry" --chapter-num 5 --chapter "Thermodynamics" --json
./boardstudy formulas --subject chemistry --json
./boardstudy upload --manifest "processed_slug/manifest.json" --filebird-folder 247 --emit-mcp
./boardstudy build --title "..." --grade "Class 11" --subject "Chemistry" --chapter-num 5 --chapter "Thermodynamics" --manifest "processed_slug/manifest.json" --emit-mcp --output payload.json
./boardstudy audit payload.json --json
./boardstudy audit-site posts_export.json --output fix_queue.json

# Local SQLite context DB & token-saving web PDF fetcher (zero HTML in AI context)
./boardstudy queue --json
./boardstudy db seed
./boardstudy db sources
./boardstudy db pending --source bseb-class12-model-2027
./boardstudy db audit-queue fix_queue.json --max-items 5 --mark-queued --json
./boardstudy fetch links "https://biharboardonline.com/modelpaperinter.html" --save-source bseb-12-2027 --board "Bihar Board" --grade "Class 12" --json
./boardstudy fetch download --source bseb-class12-model-2027 --outdir "scratch/bseb_rest" --limit 5 --json

# Media, dedup & FileBird management
./boardstudy media stats
./boardstudy media folders --search "Chemistry" --top 10 --json
./boardstudy media assign --folder 247 --ids 12345 12346
./boardstudy media dedup-apply --manifest "processed_slug/manifest.json"
./boardstudy media dedup-record --manifest "processed_slug/manifest.json" --folder 247
./boardstudy media audit-alt --limit 50 --missing-only
./boardstudy media post <post_id>

# Product previews & MCP publishing plans
./boardstudy product previews "path/to/notes" --outdir "dist/products" --count 3
./boardstudy product build "path/to/notes" --exam "JEE" --with-previews --emit-mcp

# Run unit tests
.venv/bin/python3 -m unittest discover -s tests -v
```

---

## Project Structure

```text
├── boardstudy                  # Unified master CLI wrapper
├── .env.example                # Optional env template (standalone CLI without MCP only)
├── GEMINI.md                   # BoardStudy publishing standards & rules
├── data/
│   ├── categories.json         # WordPress category name -> term ID map
│   ├── products.json           # Cached WooCommerce digital product catalog
│   ├── filebird_folders.json   # Cached FileBird virtual folder tree
│   ├── boardstudy_context.db   # SQLite DB (verified sources, pending PDFs, task memory, audit dedup)
│   └── editorial_playbook.md   # Persistent quality rules, Good vs. Bad examples & learned fixes
├── .agents/skills/
│   ├── wordpress-pdf-to-post/
│   ├── boardstudy-human-voice/
│   ├── boardstudy-media-manager/
│   ├── boardstudy-math-formulas/
│   ├── boardstudy-digital-products/
│   ├── boardstudy-quality-audit/
│   └── boardstudy-task-ops/
├── scripts/
│   ├── wp_client.py            # Shared HTTP/IPv6/retry/FileBird client
│   ├── boardstudy.py           # Master CLI entrypoint
│   ├── pdf_processor.py        # Parallel PDF -> WebP renderer (schema v2)
│   ├── banner_generator.py     # 1200x675 featured banner generator
│   ├── templates.py            # Authentic human voice templates
│   ├── math_builder.py         # MathML/KaTeX block builder & LaTeX checker
│   ├── gallery_builder.py      # Spectra gallery builder (dynamic MIME)
│   ├── post_assembler.py       # Gutenberg payload compiler (draft-enforced)
│   ├── audit_post.py           # Quality, SEO, math & anti-AI gate (exit 1 on fail)
│   ├── bulk_uploader.py        # Concurrent media uploader + FileBird assign
│   ├── context_db.py           # Local SQLite context & verified source DB
│   ├── web_fetcher.py          # Token-saving PDF link extractor & downloader
│   ├── media_manager.py        # Live media stats, alt audit & FileBird ops
│   ├── product_generator.py    # WooCommerce bundle/cover/CSV/ZIP/REST engine
│   ├── video_generator.py      # Promotional video generator
│   └── legacy/                 # Archived one-off scripts
└── tests/
    └── test_harness.py         # Automated regression tests
```
