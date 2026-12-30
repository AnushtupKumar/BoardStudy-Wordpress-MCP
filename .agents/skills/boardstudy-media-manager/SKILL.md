---
name: boardstudy-media-manager
description: >-
  Audits, organizes, and uploads WordPress media assets for BoardStudy (boardstudy.in).
  Enforces FileBird virtual folder management vs protected WooCommerce uploads, branded 1200x675 HD banners,
  1050x1050 3D product covers, 900x1282 product gallery preview screenshots, 100% alt tag compliance, and SHA-256 manifests.
---

# BoardStudy Media Manager & Asset Engine

Use this skill whenever generating banners, creating product covers, preparing product gallery screenshots, auditing media alt tags, or organizing files in the WordPress Media Library via **FileBird** on BoardStudy (`boardstudy.in`).

---

## 1. Storage Architecture: FileBird Virtual Folders vs Protected WooCommerce Storage

WordPress media on BoardStudy is split into two fundamentally different storage and access tiers:

```
├── Public Presentation Media (Managed via FileBird Plugin in wp-admin/upload.php)
│   │   # Physical storage on disk: /wp-content/uploads/YYYY/MM/
│   │   # Access: Fully public via CDN/Nginx (images, gallery screenshots, banners, sample PDFs)
│   │
│   ├── [Folder: JEE Topper Notes] (ID 698)
│   │   ├── [Subfolder: Product Covers] (ID 699)       -> 1050×1050 3D Binders (WebP)
│   │   ├── [Subfolder: Notes Preview Screenshots] (ID 700) -> 900×1282 Gallery Pages (WebP)
│   │   └── [Subfolder: Demo PDFs]                    -> Free 1-chapter sample PDFs
│   │
│   ├── [Folder: Notes 12(English)] (ID 46)           -> Physics, Chemistry, Biology, History
│   ├── [Folder: Notes 11 (English)] (ID 167)         -> Physics, Chemistry, Biology, Math
│   ├── [Folder: Class 10 Notes (English)] (ID 63)     -> Chapter 1 through Chapter 13
│   ├── [Folder: NEET Biology] (ID 282)               -> 30+ chapter folders
│   └── [Folder: Class 12 PYQ] (ID 695)               -> Previous Year Questions by subject & year
│
└── Protected Paid Downloads (Managed via WooCommerce Engine)
    # Physical storage on disk: /wp-content/uploads/woocommerce_uploads/
    # Access: Strictly PROTECTED. Blocked from direct URL access.
    # Delivery: Tokenized, authenticated, expiring download endpoints (?download_file=...).
    # Default Expiry: 180 days (6 months) | Download Limit: 35 downloads.
```

> [!IMPORTANT]
> **Strict Storage Separation:**
> - **Public Media (FileBird):** All banners, post gallery images, WooCommerce 1050×1050 covers, 900×1282 product gallery screenshots, and free sample demo PDFs must be uploaded to the standard WordPress Media Library and organized into FileBird virtual folders.
> - **Protected Paid Media (WooCommerce):** Paid full-curriculum chapter bundles and master combo ZIPs belong exclusively under `/wp-content/uploads/woocommerce_uploads/`. Never place paid digital products in public FileBird folders.

---

## 2. FileBird Virtual Folder Hierarchy & REST API Operations

FileBird manages media attachments virtually without altering physical filesystem paths. This keeps the WordPress Media Library (`wp-admin/upload.php`) clean, structured, and easy to navigate.

### FileBird REST API Endpoints:
All folder operations are available under the authenticated `/filebird/v1/` namespace:

| Action | HTTP Method | REST Route | Parameters |
| :--- | :--- | :--- | :--- |
| **Get Full Folder Tree** | `GET` | `/filebird/v1/get-folders` | Returns complete recursive folder tree with IDs and parent links. |
| **Create Folder** | `POST` | `/filebird/v1/new-folder` | `{"title": "Folder Name", "parent": <parent_id>}` (parent `0` = root). |
| **Update / Rename** | `POST` | `/filebird/v1/update-folder` | `{"id": <folder_id>, "title": "New Name", "parent": <parent_id>}` |
| **Reorder Folders** | `POST` | `/filebird/v1/update-folder-ord` | `{"id": <folder_id>, "ord": <int>}` |
| **Delete Folder** | `POST` | `/filebird/v1/delete-folder` | `{"id": <folder_id>}` |

### Standard Educational Folder Organization Pattern:
When creating new folders for classes or exams, always follow BoardStudy's 3-tier hierarchy:
```
{Exam or Class Name} (e.g., "JEE Topper Notes" or "Class 10 CBSE")
└── {Subject Name} (e.g., "Physics", "Chemistry", "Mathematics")
    └── {Content Type or Chapter} (e.g., "Notes Preview Screenshots", "Product Covers", "Chapter 01")
```

---

## 3. Visual Media Specifications & Asset Standards

Every image uploaded to BoardStudy must strictly comply with these technical and visual specifications:

### A. Featured Post Banners (1200×675 HD - 16:9)
Used as the primary thumbnail and social share preview on all NCERT notes, solutions, and question paper posts:
* **Dimensions:** 1200×675 pixels, WebP format (quality 85–90, ~45–70 KB).
* **Zero Grid Lines Mandate:** Never render graph paper, notebook grids, or artificial millimeter textures. Use dark obsidian slate backgrounds (`rgb(10, 14, 22)`).
* **3D Angled Notes Sheet:** Tilted notebook page (-4° angle) with grounding soft diffuse drop shadow, red notebook header line (`BOARDSTUDY TOPPER NOTES • NCERT EDITION`), subject-specific formulas, golden paperclip, and red ink `VERIFIED BY TOPPER` stamp.
* **Ambient Lighting:** Dual-source subject radial glow (Physics: Sky Cyan; Chemistry: Royal Violet; Maths: Coral Red; Biology: Emerald Green).

```bash
# Generate 1200x675 HD Featured Banner:
./boardstudy banner --grade "Class 11" --subject "Chemistry" --chapter "Thermodynamics" --style aurora --output banner.webp
```

### B. WooCommerce Digital Product Covers (1050×1050 HD - 1:1)
The primary featured image for WooCommerce digital store listings:
* **Dimensions:** 1050×1050 square format, WebP format (quality 85, ~50–56 KB).
* **Zero Grid Lines:** Modern dark slate studio floor with soft ambient glow.
* **3D Physical Binder Mockup:** 3D paper block edge with stacked cream/white page lines (thickness dynamically scaled with total chapter count), spine crease groove, diagonal glossy sheen reflection, embedded handwritten formula card, and conversion badges (4.9★ rating, Instant PDF Delivery, dynamic strikethrough price bar).

```bash
# Generate 1050x1050 Square Product Cover:
./boardstudy product cover --subject "Physics" --exam "JEE" --title "JEE PHYSICS" --chapters 36 --output cover.webp
```

### C. WooCommerce Product Gallery Screenshots (900×1282 HD)
Displayed in the WooCommerce **Product Gallery** (`Add product gallery images`) directly beneath/beside the main 3D cover, allowing students to inspect real internal notes pages before purchase:
* **Dimensions:** 900×1282 pixels (135 DPI, quality 80, ~40–80 KB each).
* **Source:** Extracted directly from actual chapter PDFs using PyMuPDF (`fitz`).
* **Content:** 3 to 4 representative sample pages displaying:
  1. High-clarity handwriting and clean margin rules.
  2. Hand-drawn visual diagrams (circuits, ray optics, molecular geometry, conic curves).
  3. Boxed formula derivations, toppers' calculation shortcuts, and mnemonics.
* **Implementation:** In the product REST API payload, `images` is structured with the 3D Cover first (`{"id": cover_id}`) followed by the gallery screenshots (`[{"id": preview_1}, {"id": preview_2}, {"id": preview_3}]`).

---

## 4. Alt Tag & Accessibility Compliance (100% Zero-Missing Policy)

Every uploaded media asset must have a descriptive, SEO-optimized alt tag assigned during creation:

| Media Type | Alt Tag Template | Example |
| :--- | :--- | :--- |
| **Post Gallery Page** | `{Post Title} - Page {N}` | `NCERT Class 10 Maths Chapter 14 Probability Notes - Page 1` |
| **Post Featured Banner** | `{Post Title} Featured Image` | `NCERT Class 11 Chemistry Chapter 5 Thermodynamics Notes Featured Image` |
| **Product 3D Cover** | `{Product Title} Cover` | `JEE Complete PCM Mega Bundle 87 Chapters Topper Handwritten Notes Cover` |
| **Product Gallery Preview** | `{Product Title} Sample Page {Topic}` | `JEE Mathematics Topper Notes Sample Page Matrices and Determinants` |

---

## 5. Media Upload Pipeline & FileBird Integration (REST API Default)

**Default (Fastest — Concurrent REST API via `.env`):** Use `./boardstudy upload` whenever `.env` has `WP_SITE_URL`, `WP_USER`, and `WP_APP_PASSWORD` configured (4 parallel workers, automatic retry/backoff, alt tags, and FileBird folder assignment):

```bash
./boardstudy upload --manifest "processed_slug/manifest.json" --workers 4 --filebird-folder <folder_id>
```

### Fallback (Only if `.env` is unavailable): Upload via MCP `wp_upload_media`
* For small assets (< 100 KB): Upload via `content_base64` or link upload.
* For standard assets: Call `wp_upload_media` with `filename`, `size`, and `sha256` to receive a one-time `upload_url`, curl the file with `BypassSandbox: true`, then complete the registration with `upload_id`, `title`, and `alt_text`.

### Ensure FileBird Folder Exists
Verify that the target FileBird folder (e.g. `Product Covers` or `Notes Preview Screenshots`) exists via `./boardstudy media folders --search "<name>"` (or `/filebird/v1/get-folders`). If not, create it via `./boardstudy media mkdir --title "<name>" --parent <parent_id>` (or `/filebird/v1/new-folder`).

---

## 6. CLI Diagnostic & Auditing Commands

```bash
# 1. View site-wide media statistics, MIME distribution, and storage layout:
./boardstudy media stats

# 2. Audit missing alt tags across recent media uploads:
./boardstudy media audit-alt --limit 50 --missing-only

# 3. Inspect all media (featured banner + embedded gallery pages) for a specific post:
./boardstudy media post <post_id>

# 4. Prepare bulk upload manifest with validated SHA-256 hashes and alt tags:
./boardstudy upload --dir "path/to/extracted_images" --title "Post Title" --prepare-only

# 5. Execute bulk upload from manifest:
./boardstudy upload --manifest "upload_manifest.json"
```
