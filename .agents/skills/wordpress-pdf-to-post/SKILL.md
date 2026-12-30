---
name: wordpress-pdf-to-post
description: >-
  Master pipeline for converting educational PDFs (NCERT notes, textbook chapters, solutions, question papers)
  into publication-ready, SEO-optimized WordPress posts on BoardStudy (boardstudy.in). Orchestrates
  FileBird structured media uploads, WebP rendering, Spectra image galleries, TOC blocks, math formulas,
  related WooCommerce product custom fields, and Rank Math metadata. Posts are strictly created in draft status.
---

# WordPress PDF-to-Post Generation Runbook

Use this skill whenever the user provides an educational PDF or asks to create, convert, or publish a WordPress study post on BoardStudy (`boardstudy.in`).

> [!IMPORTANT]
> **Core Architectural Directives:**
> 1. **Structured Folder Uploads (FileBird):** All extracted WebP pages and featured banners must be uploaded in a structured way and assigned to their corresponding FileBird virtual folder (e.g. `Notes 11 (English) / Chemistry / 6. Thermodynamics`). Always inspect existing folders first; create a new folder if one does not exist.
> 2. **Strict Draft Status:** Posts must **always be created in `draft` status** (`status: "draft"`). Never publish directly without editorial review.
> 3. **Related Product Interlinking:** Always check if a relevant WooCommerce digital product or exam bundle is available. If present, populate the `related_product` custom field with the product ID and embed the high-converting product conversion callout card in the post content.

---

## 1. Post Hierarchy & Block Structure

Every published study post on BoardStudy follows this block hierarchy:

1. **Introductory Section (Exactly 2 paragraphs):**
   * Loaded via `boardstudy-human-voice` skill or `./boardstudy template`.
   * Paragraph 1: Authentic human hook & motivation.
   * Paragraph 2: Accurate chapter-specific syllabus concepts.
2. **Rank Math Table of Contents Block:**
   ```html
   <!-- wp:rank-math/toc-block {"title":"Table of Contents"} /-->
   ```
3. **Primary Heading (H2):**
   ```html
   <!-- wp:heading --><h2 class="wp-block-heading">{Chapter Name} Notes</h2><!-- /wp:heading -->
   ```
4. **Spectra Image Gallery Block (`wp:uagb/image-gallery`):**
   * Single-column masonry layout (`columnsDesk: 1`, `feedLayout: "masonry"`).
   * Every embedded image item must have `alt`: `{Post Title} - Page {N}`.
5. **Related Product Conversion Callout Card (If matching store product exists):**
   * High-conversion native Gutenberg box with book icon, regular/sale price, and direct link to buy the full topper notes PDF.
6. **Secondary Heading (H2):**
   ```html
   <!-- wp:heading --><h2 class="wp-block-heading">Important Topics & Formulas</h2><!-- /wp:heading -->
   ```
7. **Key Definitions & Mathematical Formulas:**
   * Definitions in clean paragraphs with bold keywords.
   * Formulas wrapped in Gutenberg Math Blocks (`wp:math`) via `boardstudy-math-formulas`.
8. **Chapter Navigation Links:**
   * Clean anchor links linking to previous and next chapter notes/solutions.

---

## 2. End-to-End Step-by-Step Execution Workflow

### Preferred One-Shot Execution (`./boardstudy pipeline`)
Run PDF rendering, banner generation, optional concurrent upload + FileBird folder assignment, payload build, and audit in one command:
```bash
./boardstudy pipeline "path/to/notes.pdf" \
  --title "NCERT Class 11 Chemistry Chapter 5 Thermodynamics Notes" \
  --grade "Class 11" --subject "Chemistry" --chapter-num 5 --chapter "Thermodynamics" \
  --filebird-folder 247 --upload --json
```
Add `--dry-run` to generate and inspect artifacts without uploading.

### Step-by-Step Manual Execution

### Step 1: Ingest & Render PDF Pages to WebP
Convert PDF pages into high-resolution 180 DPI WebP images (parallelized + cached; auto-skips flyer covers, override with `--skip-first` / `--no-skip-first`):
```bash
./boardstudy process "path/to/notes.pdf" --title "NCERT Class 11 Chemistry Chapter 5 Thermodynamics Notes" --workers 4
```
*Outputs WebP images and canonical schema-v2 `manifest.json` in `processed_{slug}/`.*

---

### Step 2: Inspect FileBird Virtual Folder Structure & Upload
Images must be organized into their appropriate virtual folder in FileBird (`wp-admin/upload.php`):

1. **Search Existing FileBird Folders:**
   ```bash
   ./boardstudy media folders --search "Chemistry" --top 10 --json
   ```
   *(Pass `--refresh` to update the local cache from live FileBird API. Never read `data/filebird_folders.json` directly into context.)*

2. **Create New Folder (If Missing):**
   If the chapter or subject folder does not exist, create it under the proper parent:
   ```bash
   ./boardstudy media mkdir --title "5. Thermodynamics" --parent 241
   ```

3. **Upload Media Concurrently with Alt Tags & FileBird Assignment:**
   ```bash
   # Upload directly from the canonical manifest.json with 4 workers + FileBird assignment
   ./boardstudy upload --manifest "processed_{slug}/manifest.json" --workers 4 --filebird-folder <folder_id>

   # Or prepare a fresh manifest from an existing image folder
   ./boardstudy upload --dir "processed_{slug}" --title "{Post Title}" --prepare-only
   ```

---

### Step 3: Generate Branded Featured Banner (1200×675 HD)
Render a modern Aurora slate-glow featured banner (zero grid lines):
```bash
./boardstudy banner --grade "Class 11" --subject "Chemistry" --chapter "Chapter 5: Thermodynamics" --style aurora --output banner.webp
```
Upload the banner and all WebP pages in parallel via the REST API uploader (default — requires `.env`):
```bash
./boardstudy upload --manifest "processed_slug/manifest.json" --workers 4 --filebird-folder <folder_id>
```
Ensure the banner alt tag is set to `{Post Title} Featured Image` (fall back to MCP `wp_upload_media` only if `.env` is unavailable).

---

### Step 4: Check Related Digital Products & Assemble Payload
The pipeline automatically matches the subject and class to the live WooCommerce digital products catalog:

| Subject & Class | Target Related Product ID | Product Title & Live Link |
| :--- | :---: | :--- |
| **Chemistry (Class 11 / 12 / JEE)** | **`#153030`** | [JEE Chemistry Topper Notes (27 Ch)](https://boardstudy.in/download/jee-chemistry-notes-27-chapters/) |
| **Physics (Class 11 / 12 / JEE)** | **`#153029`** | [JEE Physics Topper Notes (36 Ch)](https://boardstudy.in/download/jee-physics-notes-36-chapters/) |
| **Mathematics (Class 11 / 12 / JEE)**| **`#153031`** | [JEE Mathematics Topper Notes (24 Ch)](https://boardstudy.in/download/jee-mathematics-notes-24-chapters/) |
| **Complete PCM Combo (JEE)** | **`#153028`** | [Complete PCM Mega Bundle (87 Ch)](https://boardstudy.in/download/jee-pcm-mega-bundle-87-chapters/) |
| **Social Science (Class 10)** | **`#104997`** | [Class 10 Social Science Notes (Hindi)](https://boardstudy.in/download/class-10-social-science-notes-in-hindi/) |
| **Science (Class 10)** | **`#18420`** | [Class 10 Science Notes PDF Download](https://boardstudy.in/download/class-10-science-notes-pdf-download/) |

Assemble the complete Gutenberg payload (auto-linking the product and setting status strictly to `draft`):
```bash
./boardstudy build \
  --title "NCERT Class 11 Chemistry Chapter 5 Thermodynamics Notes" \
  --grade "Class 11" \
  --subject "Chemistry" \
  --chapter-num 5 \
  --chapter "Thermodynamics" \
  --category "Notes (CBSE)" \
  --manifest "processed_{slug}/manifest.json" \
  --featured-media <banner_attachment_id> \
  --slug "ncert-class-11-chemistry-chapter-5-thermodynamics-notes" \
  --require-uploaded \
  --output post_payload.json
```

---

### Step 5: Audit Post Quality & Compliance
Verify the payload against anti-AI voice rules, math accuracy, and alt tag completeness:
```bash
./boardstudy audit post_payload.json
```
Ensure the audit reports `Overall Status: ✓ PASS (Score: 100/100)` before proceeding.

---

### Step 6: Create WordPress Post in Draft Status
Call `wp_create_post` using the assembled payload parameters:
* `title`: Full standardized title
* `slug`: Verified typo-free slug
* `content`: Complete Gutenberg block markup (including the related product callout card)
* `featured_media`: Banner attachment ID
* `categories`: Target category term ID
* `excerpt`: Concise 1–2 sentence human summary (REST API field name; `audit_post.py` accepts either `excerpt` or `post_excerpt`)
* `status`: **`draft`** (strictly enforced; `./boardstudy build` rejects non-draft unless `--allow-publish`)
* `meta`:
  * `rank_math_focus_keyword`: Target keyword
  * `rank_math_description`: Target meta description
  * `related_product`: `<related_product_id>` (e.g., `153030`)
