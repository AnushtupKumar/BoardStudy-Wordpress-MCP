---
name: boardstudy-digital-products
description: >-
  Packages, generates, and publishes WooCommerce digital products, exam bundles, 1050x1050 square covers,
  product gallery sample screenshots, and searchable chapter index tables on BoardStudy (boardstudy.in).
  Enforces FileBird media management vs protected WooCommerce uploads, 6-month download expiry, and zero-error Rank Math SEO.
---

# BoardStudy Digital Products & Exam Bundles Engine

Use this skill whenever packaging, creating, or publishing downloadable study materials (such as JEE Topper Notes, NEET question banks, or Board Exam revision packs) on BoardStudy (`boardstudy.in`).

---

## 1. Catalog Architecture & High-Conversion Bundle Strategy

Rather than listing dozens of fragmented single-chapter PDFs (which causes student decision fatigue and cart abandonment), organize study materials into structured bundle packages:

* **Multi-Subject Repositories (e.g. JEE, NEET, Class 10 All Subjects):**
  * Auto-structures into **Individual Subject Products** + a **Complete Master Mega Bundle** combining all subjects.
  * The Mega Bundle is the primary catalog featured item (`Is featured?: 1`).
* **Single-Subject Repositories (e.g. Class 10 Science, Class 12 Maths):**
  * Auto-structures into 1 comprehensive subject product indexed by chapters.
* **Standard Store Pricing:**
  * **Single Subject Products:** Regular Price (MRP): **₹349** | Sale Price: **₹99** (~72% discount).
  * **Master Mega Bundle (All Subjects Combined):** Regular Price (MRP): **₹599** | Sale Price: **₹199** (~67% discount).
* **Core Product Flags:** Always `Type: simple`, `Virtual: 1`, `Downloadable: 1`, `Sold individually?: 1`, and `Tax status: taxable`.
* **Download Delivery Lifecycle:**
  * **`download_limit`:** `35` (generous allowance across multiple student devices while preventing abuse).
  * **`download_expiry`:** `180` days (**6 months by default** for complete student exam revision cycles).

---

## 2. Visual Artwork & Product Gallery Architecture

High-converting digital study products require dual visual presentation: a realistic 3D physical cover plus real handwritten notes preview screenshots in the product gallery.

### A. Universal 3D Realistic Square Cover (1050×1050 HD)
The primary featured image is rendered as a tangible 3D physical book/binder:
* **Canvas Format:** 1050×1050 square format, dark studio background `rgb(10, 14, 22)`.
* **Zero Grid Lines:** Strictly zero millimeter lines, graph textures, or artificial grids.
* **Realistic 3D Book & Binder Architecture:**
  * **Grounding Studio Shadow:** Diffuse soft shadow + contact shadow grounding the book on the studio floor.
  * **3D Paper Block Thickness:** Side and top paper edge perspective with stacked white/cream page lines (thickness dynamically scaled with total chapter count).
  * **Hardcover Detailing:** Rounded spine highlight, deep crease groove line, and diagonal glossy sheen reflection across the cover.
  * **Embedded Sample Snippet Card:** Realistic student notes preview card with verified subject formulas embedded directly on the cover.
  * **Floating Conversion Badges:**
    * Top-Left: `BOARDSTUDY STORE` official badge.
    * Top-Right: Glassmorphic 5-star trust rating pill (`★ 4.9 (1.3k+)`).
    * Left Side: Floating `Instant PDF Delivery` card with PDF document icon.
    * Bottom Bar: High-conversion pricing card with dynamic red strikethrough MRP, `SAVE XX%` discount badge, and `Secure Checkout • Lifetime Access` guarantee.
* **Ambient Lighting Palettes (Auto-Mapped by Subject):**
  * **Physics / Physical Sciences:** Sky Cyan `#0EA5E9` + Royal Blue `#3B82F6`
  * **Chemistry / Chemical Sciences:** Royal Violet `#A855F7` + Indigo `#6366F1`
  * **Mathematics:** Vibrant Coral Red `#EF4444` + Bright Orange `#F97316`
  * **Biology / Life Sciences:** Emerald Green `#10B981` + Teal `#0D9488`
  * **Master Mega Combo / Bundle:** Gold Amber `#F59E0B` + Electric Violet `#8B5CF6`
  * **Default / Other:** Royal Indigo `#6366F1` + Slate Blue `#3B82F6`
* **Zero Emoji Tofu:** Never render raw unicode emojis into PIL canvas (which causes empty boxes `[]`). Use mathematical vector polygons for stars (`draw.polygon` 5-point stars in gold `#FBBF24`).

### B. Product Gallery Screenshots (Real PDF Sample Pages)
Directly beneath/beside the main product cover, students inspect the **Product Gallery** (`Add product gallery images` in WooCommerce):
* **Quantity:** 3 to 4 high-resolution sample pages extracted from representative chapters.
* **Dimensions & Format:** 900×1282 WebP (135 DPI, quality 80, ~40-80 KB each).
* **Content:** Crystal-clear handwriting samples showing:
  1. Formula derivations & law statements.
  2. Hand-drawn visual diagrams (circuits, ray optics, reaction mechanisms, coordinate graphs).
  3. Problem-solving shortcut boxes & topper mnemonics.
* **WooCommerce Implementation:** In the REST API payload, `images` is an array where the **1st item** is the 3D Cover (`{"id": cover_id}`) and **subsequent items** are the Gallery Screenshots (`[{"id": preview_1}, {"id": preview_2}, {"id": preview_3}]`).

---

## 3. Media Architecture: FileBird Folders vs WooCommerce Uploads

Understanding the separation between public presentation media and paid downloadable assets is critical:

| Storage Domain | Underlying Server Directory | Purpose & Management | Access Policy |
| :--- | :--- | :--- | :--- |
| **Public Store Media** | `/wp-content/uploads/demos/` & `/wp-content/uploads/YYYY/MM/` | Product 3D covers, product gallery screenshots, and **free chapter demo PDFs**. Organized inside WordPress Admin via the **FileBird** plugin. | Fully public via CDN/Nginx. |
| **Protected WooCommerce Downloads** | `/wp-content/uploads/woocommerce_uploads/...` | **Paid** full single-subject PDF zips and complete master combo bundles. | **Protected.** Blocked from direct public access. Delivered exclusively via WooCommerce authenticated expiring download tokens (`?download_file=...`). |

### FileBird Virtual Folder Hierarchy:
Inside WordPress Media Library (`wp-admin/upload.php`), categorize assets using FileBird virtual folders:
* `JEE Topper Notes` (Root Folder)
  * `Product Covers` (1050×1050 WebP artwork)
  * `Notes Preview Screenshots` (900×1282 gallery sample pages)
  * `Demo PDFs` (Free 1-chapter sample PDFs)

---

## 4. Rank Math SEO Strict Compliance Engine (Zero-Error Standard)

Rank Math applies exact string matching for its Basic SEO tests. To achieve a **100/100 SEO Score** and eliminate all 6 Basic SEO errors:

| Rank Math Check | Root Cause of Failure | Mandatory Standard & Solution |
| :--- | :--- | :--- |
| **1. Focus Keyword in SEO Title** | Missing exact contiguous string in `<title>`. | Start `rank_math_title` with the exact focus keyword: e.g. `{Focus Keyword} PDF - Class 11 & 12 Topper Notes`. |
| **2. Focus Keyword in Meta Description** | Phrase broken up or missing in description snippet. | Start `rank_math_description` with: `Download {Focus Keyword} PDF for Class 11 & 12. Complete {N} chapters covering...` |
| **3. Focus Keyword in URL Slug** | Slug has words missing from the keyword. | Ensure every word in `rank_math_focus_keyword` exists in the product slug (e.g. keyword: `jee physics notes` -> slug: `jee-physics-notes-36-chapters`). |
| **4. Keyword at Beginning of Content** | Focus keyword absent in the first 10% of text. | Put the exact focus keyword inside the opening sentence in bold: `<p>Ace your preparation with comprehensive <strong>{Focus Keyword}</strong> prepared by top rankers...</p>`. |
| **5. Keyword in Content** | Keyword density is zero or too low. | Use the exact keyword naturally 3 to 5 times across headings and paragraphs (1.0%–1.5% keyword density). |
| **6. Minimum 600 Words Length** | Product descriptions under 600 words trigger error. | **Mandatory 650+ Words Blueprint:**<br>1. Overview & Topper Pedigree (~100 words)<br>2. Why Choose BoardStudy Notes (~120 words)<br>3. Branch-by-Branch Syllabus Highlights (~150 words)<br>4. Topper Revision & Study Strategy (~100 words)<br>5. Frequently Asked Questions (4 FAQs) (~150 words)<br>6. Complete Chapter Index Table with file sizes (~150 words). |

---

## 5. Complete Field Architecture & Custom Meta Specifications

### A. Downloadable Files Engine
* `virtual`: `true`
* `downloadable`: `true`
* `download_limit`: `35`
* `download_expiry`: `180` (6 months default)
* `downloads` array:
  ```json
  [
    {
      "name": "JEE Physics Complete Notes (36 Chapters PDF)",
      "file": "https://boardstudy.in/wp-content/uploads/woocommerce_uploads/sample_physics.pdf"
    }
  ]
  ```

### B. Product Demo Custom Fields (ACF)
Shows clickable sample chapter demo links with pointing finger icons (`👉 Physics Demo`) directly beneath the "Add to cart" / "Buy Now" CTA buttons:
* **Metabox:** `Product Demo`
* **Data Format:** Object with `{"title": "...", "url": "...", "target": ""}`
* **Meta Keys & Required ACF Field Hash Keys:**
  | Meta Key | ACF Field Key | Description |
  | :--- | :--- | :--- |
  | `product_demo_link_1` | `field_677e8adb03a0c` | Primary Subject Demo PDF Link |
  | `product_demo_link_2` | `field_677ea45ec46cf` | Secondary Subject Demo PDF Link (for combos) |
  | `product_demo_link_3` | `field_677ea467c4f3f` | Tertiary Subject Demo PDF Link (for combos) |

### C. Product Variation Custom Fields (ACF Variation Switcher)
Renders sleek clickable pill buttons (`[Phy] [Phy + Chem] [Complete PCM]`) directly above the "Add to cart" / "Buy Now" CTA buttons, allowing students to seamlessly switch between bundle variations without complex variable products:
* **Metabox:** `Product Variation`
* **Data Format:** Object with `{"title": "...", "url": "...", "target": ""}`
* **Meta Keys & Required ACF Field Hash Keys:**
  | Meta Key | ACF Field Key | Description |
  | :--- | :--- | :--- |
  | `related_product_1` | `field_674b384b934bf` | Variation Button 1 (e.g. Single Subject: `Phy`) |
  | `related_product_2` | `field_674b3885934c0` | Variation Button 2 (e.g. 2-Subject: `Phy + Chem`) |
  | `related_product_3` | `field_674b38a0934c1` | Variation Button 3 (e.g. 2-Subject: `Phy + Math`) |
  | `related_product_4` | `field_674b3b8c52caa` | Variation Button 4 (e.g. Mega Bundle: `Complete PCM`) |
  | `related_product_5` | `field_674b3b9152cab` | Variation Button 5 (Optional additional bundle) |

---

## 6. Complete REST API Publishing Payload Template (`wp_rest_write`)

When publishing or updating products via `/wc/v3/products`, deliver this complete structured payload:

```json
{
  "name": "JEE Main & Advanced Physics Topper Handwritten Notes (36 Chapters PDF)",
  "slug": "jee-physics-notes-36-chapters",
  "type": "simple",
  "regular_price": "349",
  "sale_price": "99",
  "virtual": true,
  "downloadable": true,
  "download_limit": 35,
  "download_expiry": 180,
  "sold_individually": true,
  "featured": false,
  "images": [
    {
      "id": 153036,
      "alt": "JEE Physics Topper Handwritten Notes 36 Chapters Cover"
    },
    {
      "id": 153042,
      "alt": "JEE Physics Topper Notes Sample Page Vectors and Kinematics"
    },
    {
      "id": 153043,
      "alt": "JEE Physics Topper Notes Sample Page Kinematics and Motion"
    },
    {
      "id": 153044,
      "alt": "JEE Physics Topper Notes Sample Page Capacitors and Circuits"
    }
  ],
  "categories": [{"id": 1278}],
  "tags": [{"name": "jee-physics"}, {"name": "handwritten-notes-pdf"}],
  "short_description": "<ul><li><strong>Instant PDF delivery.</strong></li><li><strong>Revise full subject within a few hours.</strong></li><li><strong>Designed for Top Rank in JEE.</strong></li><li>Trusted by <strong>1300+ students</strong>.</li></ul>",
  "description": "<h2>JEE Physics Notes – Complete Class 11 & 12 Handwritten Study Material</h2><p>Ace your engineering entrance preparation with comprehensive <strong>JEE Physics Notes</strong>...</p>...(650+ words total with Chapter Table and FAQs)...",
  "downloads": [],
  "meta_data": [
    {
      "key": "product_demo_link_1",
      "value": {
        "title": "Physics Demo Chapter",
        "url": "https://boardstudy.in/wp-content/uploads/woocommerce_uploads/sample_physics.pdf",
        "target": ""
      }
    },
    {"key": "_product_demo_link_1", "value": "field_677e8adb03a0c"},
    {
      "key": "related_product_1",
      "value": {
        "title": "Phy",
        "url": "https://boardstudy.in/download/jee-physics-notes-36-chapters/",
        "target": ""
      }
    },
    {"key": "_related_product_1", "value": "field_674b384b934bf"},
    {
      "key": "related_product_2",
      "value": {
        "title": "Phy + Chem",
        "url": "https://boardstudy.in/download/jee-pcm-mega-bundle-87-chapters/",
        "target": ""
      }
    },
    {"key": "_related_product_2", "value": "field_674b3885934c0"},
    {
      "key": "related_product_3",
      "value": {
        "title": "Complete PCM",
        "url": "https://boardstudy.in/download/jee-pcm-mega-bundle-87-chapters/",
        "target": ""
      }
    },
    {"key": "_related_product_3", "value": "field_674b3b8c52caa"},
    {"key": "rank_math_title", "value": "JEE Physics Notes PDF - Class 11 & 12 Topper Notes"},
    {"key": "rank_math_description", "value": "Download JEE Physics Notes PDF for Class 11 & 12. Complete 36 chapters covering Mechanics, Electrodynamics & Optics with topper formulas and shortcuts."},
    {"key": "rank_math_focus_keyword", "value": "jee physics notes"},
    {"key": "rank_math_robots", "value": ["index"]},
    {"key": "rank_math_primary_product_cat", "value": "1278"},
    {"key": "site-sidebar-layout", "value": "default"},
    {"key": "ast-site-content-layout", "value": "default"}
  ]
}
```

### Tool Selection: WooCommerce MCP vs. REST API vs. CPT Tools

When interacting with WooCommerce products in agent workflows:

1. **`wp_rest_read` / `wp_rest_write` (Recommended Standard for Full Product CRUD):**
   * **Direct Endpoint:** `/wc/v3/products` and `/wc/v3/products/{id}`.
   * **Why it is superior:** 100% full-fidelity support for complex nested `meta_data` arrays (ACF variation switchers `related_product_*`, demo links `product_demo_link_*`, and Rank Math SEO fields), `images` array (featured cover + gallery screenshots), and `downloads`.
2. **`wp_list_cpt_items(rest_base: "product")` (Fast Search & Listing):**
   * Excellent for quickly listing, pagination, and searching products by title, slug, or date without pulling large WooCommerce option payloads.
3. **Dedicated WooCommerce MCP Abilities (`wp_ability_woocommerce_*`):**
   * Only support basic catalog fields (`name`, `price`, `description`). They **strip custom `meta_data`** and will silently drop ACF variation buttons and Rank Math SEO data. Do not use for creating or updating BoardStudy products.
4. **Dedicated WooCommerce Tools (`wp_wc_*`):**
   * Only provide `wp_wc_batch_update_products` (which simply wraps `/wc/v3/products/batch`). If enabled in wp-admin (`Easy MCP AI › Tools`), it can be used for batching, but `wp_rest_write` provides identical functionality with granular error control.

---

## 7. Master CLI Workflows (`./boardstudy product`)

```bash
# 1. Scan any directory of PDFs (extracts subjects, chapters, and sizes):
./boardstudy product scan "path/to/notes"

# 2. Generate 1050x1050 square product cover for any subject/exam:
./boardstudy product cover --subject "Biology" --exam "NEET" --title "NEET BIOLOGY" --chapters 38 --output "cover.webp"

# 3. Generate ready-to-import WooCommerce CSV (with 180-day expiry & meta):
./boardstudy product csv "path/to/notes" --exam "CBSE" --grade "Class 10" --output "cbse10_products.csv"

# 4. Package chapter PDFs into subject and combo ZIP archives:
./boardstudy product zip "path/to/notes" --exam "CBSE" --outdir "dist/downloads"

# 5. Run full pipeline (Covers + CSV + ZIP Packaging) for any directory:
./boardstudy product build "path/to/notes" --exam "JEE" --grade "Class 11 & 12" --outdir "dist/products"

# 6. Publish products directly via WooCommerce REST API (uses WC_CK/WC_CS or WP_USER/WP_APP_PASSWORD from .env):
./boardstudy product publish "path/to/notes" --exam "JEE"

# 7. Refresh cached data/products.json used for post interlinking:
./boardstudy sync products
```
