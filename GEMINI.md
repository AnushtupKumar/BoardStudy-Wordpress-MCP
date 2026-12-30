# BoardStudy WordPress Standards & Architecture (boardstudy.in)

This repository contains tools, scripts, and skills for publishing educational content (NCERT Notes, Solutions, Previous Year Question Papers) and managing WooCommerce digital study products on **BoardStudy** (`boardstudy.in`).

Whenever creating, modifying, or auditing posts and products on this site, strictly adhere to these core architectural principles.

---

## 1. Core Publishing Principles

1. **Authentic Human Voice (Zero AI Fluff):** Never publish generic AI-generated prose. Every study article must strictly follow BoardStudy's authentic human text patterns and tone.
2. **Zero Grid Lines on Artwork:** Never use notebook grid lines, graph paper, or artificial textures on featured banners or product covers. Always use modern dark slate backgrounds with soft ambient radial glows.
3. **100% Alt Tag Accessibility:** Every uploaded media asset must have descriptive alt text matching its parent post or product title.
4. **Strict Mathematical Accuracy:** All algebraic identities, geometric theorems, and derivations must be mathematically verified and encoded in Gutenberg Math Blocks (`wp:math`).
5. **High-Conversion Digital Store Catalog:** Study materials are organized into high-value bundles (Single Subjects at **₹99**, Mega Combo Bundles at **₹199**).
6. **Structured FileBird Media & Strict Draft Status:** Always inspect and assign media to structured FileBird virtual folders. Posts must always be created in `draft` status for editorial review.
7. **Related Product Interlinking:** Every free notes post must interlink with its matching store digital product via the `related_product` custom field and a native Gutenberg product callout card.

---

## 2. Specialized Agent Skills Directory

Detailed runbooks, copywriting templates, design specs, and test procedures are modularized into dedicated skills under [`.agents/skills/`](file:///home/anushtup/Projects/BoardStudy%20Wordpress/.agents/skills/):

| Skill Name | Purpose & Domain | Runbook Reference |
| :--- | :--- | :--- |
| **`wordpress-pdf-to-post`** | Master end-to-end PDF-to-Gutenberg post conversion pipeline. | [SKILL.md](file:///home/anushtup/Projects/BoardStudy%20Wordpress/.agents/skills/wordpress-pdf-to-post/SKILL.md) |
| **`boardstudy-human-voice`** | Exact authentic human text templates by class, subject, and category. | [SKILL.md](file:///home/anushtup/Projects/BoardStudy%20Wordpress/.agents/skills/boardstudy-human-voice/SKILL.md) |
| **`boardstudy-media-manager`** | 1200×675 HD banners, 180 DPI WebP, alt tag auditing, and bulk uploads. | [SKILL.md](file:///home/anushtup/Projects/BoardStudy%20Wordpress/.agents/skills/boardstudy-media-manager/SKILL.md) |
| **`boardstudy-math-formulas`** | KaTeX LaTeX annotations, MathML generation, and verified identities. | [SKILL.md](file:///home/anushtup/Projects/BoardStudy%20Wordpress/.agents/skills/boardstudy-math-formulas/SKILL.md) |
| **`boardstudy-digital-products`** | WooCommerce digital products, 1050×1050 covers, bundles, and REST publishing. | [SKILL.md](file:///home/anushtup/Projects/BoardStudy%20Wordpress/.agents/skills/boardstudy-digital-products/SKILL.md) |
| **`boardstudy-quality-audit`** | Automated and manual pre-publish quality audits and compliance scoring. | [SKILL.md](file:///home/anushtup/Projects/BoardStudy%20Wordpress/.agents/skills/boardstudy-quality-audit/SKILL.md) |
| **`boardstudy-task-ops`** | 3-role Planner → Executor → Reviewer task automation, DoD rubrics, Resume Queue, and playbook rules. | [SKILL.md](file:///home/anushtup/Projects/BoardStudy%20Wordpress/.agents/skills/boardstudy-task-ops/SKILL.md) |

---

## 3. Post Layout & Block Hierarchy Blueprint

Every published study post must strictly adhere to this block sequence:

```
1. [Introductory Section]       Exactly 2 paragraphs (Pattern loaded via boardstudy-human-voice)
2. [Rank Math TOC Block]        <!-- wp:rank-math/toc-block {"title":"Table of Contents"} /-->
3. [Primary Heading H2]         <!-- wp:heading --><h2 class="wp-block-heading">{Chapter} Notes</h2><!-- /wp:heading -->
4. [Spectra Image Gallery]      <!-- wp:uagb/image-gallery {"columnsDesk":1,"feedLayout":"masonry"} -->
5. [Related Product Card]       <!-- wp:group --> High-converting store package CTA card <!-- /wp:group -->
6. [Secondary Heading H2]       <!-- wp:heading --><h2 class="wp-block-heading">Important Topics & Formulas</h2><!-- /wp:heading -->
7. [Definitions & Math Blocks]  Bold key definitions + Gutenberg Math Blocks (wp:math)
8. [Chapter Navigation Links]   Anchor links to previous and next chapter notes
```

---

## 4. Master CLI Quick Reference (`./boardstudy`)

The unified CLI tool `./boardstudy` (powered by `.venv/bin/python3`) automates all workflows:

```bash
# One-shot end-to-end pipeline (PDF -> WebP -> Banner -> Contact Sheet -> MCP Plan -> Build -> Audit):
./boardstudy pipeline "path/to/notes.pdf" --title "..." --grade "Class 11" --subject "Chemistry" --chapter-num 5 --chapter "Thermodynamics" --emit-mcp --json

# Batch convert a folder or CSV/YAML list of chapters (auto-links prev/next + contact sheets):
./boardstudy batch --dir "path/to/chapters" --grade "Class 11" --subject "Chemistry" --emit-mcp

# Extract draft headings, topics, suggested title/slug & candidate formulas from a PDF:
./boardstudy extract "path/to/notes.pdf" --json

# Visual smoke-check contact sheet (flags potential blank pages):
./boardstudy preview --manifest "processed_slug/manifest.json" --banner "processed_slug/featured_banner.webp"

# Sync caches from MCP JSON responses (zero .env needed) or optional direct REST:
./boardstudy sync products --from-json products_export.json
./boardstudy sync folders --from-json folders_export.json
./boardstudy sync posts --from-json posts_export.json

# Verified formulas (data/formulas/*.json) & syntax/MathML validator:
./boardstudy formulas --subject chemistry --json
./boardstudy formulas --verify "\\frac{a}{b}"

# Media deduplication (data/media_hashes.json):
./boardstudy media dedup-apply --manifest "processed_slug/manifest.json"
./boardstudy media dedup-record --manifest "processed_slug/manifest.json" --folder <folder_id>

# Product previews (top 3 visually rich 900x1282 WebP pages + free demo PDF) & MCP plan:
./boardstudy product previews "path/to/notes" --outdir "dist/products" --count 3
./boardstudy product build "path/to/notes" --exam "JEE" --with-previews --emit-mcp

# Post-publish site health audit & prioritized fix queue:
./boardstudy audit-site posts_export.json --output fix_queue.json

# Local SQLite context DB (verified sources, pending PDFs, task memory, audit dedup):
./boardstudy queue --json
./boardstudy verify-links --file "scratch/links.md" --json
./boardstudy db sources
./boardstudy db pending --source <source_id>
./boardstudy db mark-uploaded --source <id> --filename "<name>" --drive-file-id <fid> --drive-folder-id <folder_id>
./boardstudy db log-task --row 2 --summary "..." --source-url "..." --drive-folder-id "..." --completed "..." --remaining "..."
./boardstudy db audit-queue fix_queue.json --max-items 5 --mark-queued --json
./boardstudy db search "thermodynamics mind map" --type mind_map --json

# Unified Content Vault (PDFs, 1-page mind maps, images, web Markdown, MCQs/quizzes):
./boardstudy vault ingest "path/to/mindmap.pdf" --title "Thermodynamics Mind Map" --grade "Class 11" --subject "Chemistry"
./boardstudy vault save-web --title "BSEB 2027 Pattern" --url "https://..." --input page.md
./boardstudy vault save-quiz --title "Class 12 Physics Ch 1 MCQs" --input mcqs.json
./boardstudy vault list --type quiz_mcq --json

# Token-saving web PDF link extractor & downloader (zero HTML in AI context; skips anti-bot gates):
./boardstudy fetch links "https://biharboardonline.com/modelpaperinter.html" --save-source bseb-12-2027 --board "Bihar Board" --grade "Class 12" --json
./boardstudy fetch download --source <source_id> --outdir "scratch/downloads" --limit 5 --json

# Process PDF to 180 DPI WebP & canonical manifest.json (parallel + cached):
# Note: For Google Docs sources, export directly via `gdrive readonly export <doc_id> <out>.pdf --format pdf`
# (preserves Hindi/Devanagari & tables better than .docx round-trip). For raw .docx files, convert to PDF first via LibreOffice.
./boardstudy process "path/to/notes.pdf" --title "Post Title" --workers 4

# Generate 1200x675 HD featured banner (aurora / studio / royal):
# Always inspect the rendered banner visually (no missing-glyph □ tofu boxes, no truncated titles, no wrong hardcoded formulas).
./boardstudy banner --grade "Class 10" --subject "Maths" --chapter "Probability" --style aurora --output banner.webp

# View authentic human text template (single source of truth in scripts/templates.py):
./boardstudy template --category "Notes (CBSE)" --grade "Class 10" --subject "Maths" --chapter "Probability" --json

# Assemble complete Gutenberg JSON payload (strictly draft unless --allow-publish):
./boardstudy build --title "..." --grade "..." --subject "..." --chapter-num 5 --chapter "..." --manifest manifest.json --output payload.json

# Audit post payload (exits non-zero on blockers; supports --json):
./boardstudy audit payload.json

# Media management (live stats, FileBird search/create/assign, alt audit, post inspect):
# Note: Load .env explicitly when running standalone REST commands in bash; if `media mkdir` returns 401, create folders via MCP `wp_rest_write` POST `/filebird/v1/new-folder`.
./boardstudy media stats
./boardstudy media folders --search "Chemistry" --top 10 --json
./boardstudy media mkdir --title "New Folder" --parent <parent_id>
./boardstudy media assign --folder <folder_id> --ids <id1> <id2>
./boardstudy media audit-alt --limit 50 --missing-only
./boardstudy media post <post_id>

# Concurrent bulk upload with retry/backoff & FileBird folder assignment (DEFAULT when .env is configured; fallback to MCP wp_upload_media only without .env):
./boardstudy upload --manifest "processed_slug/manifest.json" --workers 4 --filebird-folder <folder_id>

# WooCommerce digital products engine (Scan, covers, CSV, ZIP, REST publish):
./boardstudy product scan "path/to/notes"
./boardstudy product cover --subject "Biology" --exam "NEET" --title "NEET BIOLOGY" --chapters 38 --output cover.webp
./boardstudy product build "path/to/notes" --exam "JEE" --grade "Class 11 & 12" --outdir "dist/products"
./boardstudy product publish "path/to/notes" --exam "JEE"

# Auth: MCP-first (no .env required inside Antigravity).
# Optional .env (.env.example) is only for standalone CLI REST calls: WP_SITE_URL, WP_USER, WP_APP_PASSWORD, WC_CK, WC_CS
```
