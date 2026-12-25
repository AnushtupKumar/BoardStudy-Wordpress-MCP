# BoardStudy Cloud Automations (Antigravity Remote Agents)

This repository is ready to connect to an **Antigravity Remote Agent** via GitHub. No `.env` file is required — authentication is handled through the **WordPress MCP**, **Google Drive**, and **Google Sheets** plugins.

---

## 1. Before Pushing to GitHub

Your `.gitignore` already excludes `.env`, `.venv/`, `dist/`, `scratch/`, `processed_*/`, `JEE_Topper_Notes/`, `*.pdf`, `*.zip`, `*.webp`, and `*.mp4`.

Wait — double-check `assets/backdrops/`! If you want the **5 lightweight reusable AI subject backdrops** (10–24 KB each, 88 KB total) included in GitHub so Cloud Automations produce the exact same banners, add this exception to `.gitignore`:
```gitignore
!assets/backdrops/*.webp
```
Then push to a **private** GitHub repository:
```bash
git status
git add .
git commit -m "Initial BoardStudy WordPress automation harness"
git remote add origin https://github.com/<your-username>/<your-private-repo>.git
git push -u origin main
```

---

## 2. Connect in Antigravity Web (Remote Agents)

1. Connect your private **GitHub repository** to the Remote Agent workspace.
2. Enable plugins/MCP:
   - **Google Drive** (`gdrive`)
   - **Google Sheets** (`gsheets`)
   - **WordPress MCP** (`wordpress`)
3. Import [`templates/task_sheet_template.csv`](../templates/task_sheet_template.csv) into a Google Sheet (replace `REPLACE_*` IDs; rows with `status=example` are safely ignored).
4. Create the two Cloud Automations below via **`/automation`** in Antigravity Web.

---

## 3. Automation 1 — Drive & Task Sheet Runner

- **Suggested schedule:** `CRON_TZ=Asia/Kolkata 0 */3 * * *` (every 3 hours, or daily at 9:00 AM)
- **Copy-paste prompt:**

```text
You are running the BoardStudy Cloud Task Sheet & Drive Automation for boardstudy.in.
Follow GEMINI.md and the relevant .agents/skills/*/SKILL.md files strictly.

Inputs (update these two names/IDs after importing):
- Task Sheet: <YOUR_GOOGLE_SHEET_NAME_OR_ID> (tab: Sheet1)
- Watch Drive Folder: <YOUR_DRIVE_FOLDER_NAME_OR_ID>

Execution steps:
1. Check Watch Drive Folder for any PDF files whose Drive file ID is NOT already listed in the Task Sheet's `drive_source` or `notes` columns. For each new PDF, append a new row with `status = pending`, `action = create_post`, `drive_source = <drive_file_link>`, and `notes = auto-discovered from Drive`.
2. Read all rows where `status = pending` (ignore `example`, `done`, `draft_created`, `needs_review`, `error`). Process up to 3 rows per run, sorted by priority (`high` > `normal` > `low`).
3. Immediately update the chosen row's `status` to `in_progress` and `updated_at` (ISO 8601 IST) before making any changes, to prevent duplicate work.
4. Execute based on `action`:
   - `create_post`:
     a) Download the PDF from Google Drive into `scratch/`.
     b) Run `./boardstudy extract` (if title/grade/subject/chapter columns are blank) and `./boardstudy pipeline "<pdf>" --title "..." --grade "..." --subject "..." --chapter-num "..." --chapter "..." --emit-mcp --json` (uses parallel WebPs + 2x supersampled banner with real PDF preview + contact sheet + audit).
     c) Visually verify `preview_grid.webp` for blank/flyer/rotated pages.
     d) Upload images + banner via `wp_upload_media` with 100% alt-text compliance.
     e) Assign ALL uploaded media IDs to `filebird_folder_id` via `wp_rest_write` route `/filebird/v1/assign-folder` with body `{"folderId": <id>, "ids": [...]}` (NOTE: must be camelCase `folderId`). Confirm folder count increased.
     f) Ensure post content uses the authentic voice from `scripts/templates.py`, dark-slate product CTA card from `build_related_product_card()`, verified live product URL/prices from `wp_rest_read` `/wc/store/v1/products`, and passes `./boardstudy audit` with 0 blockers.
     g) Create post strictly with `status: "draft"` via `wp_create_post`.
     h) Save ACF `related_product` via `wp_acf_update_fields` (never rely on `meta.related_product` inside `wp_create_post`).
     i) Generate a preview link via `wp_create_preview_link` and write `status = draft_created`, `result_url = <preview_url>`, and summary in `notes`.
   - `create_product`:
     a) Download PDFs from Drive folder into `scratch/`.
     b) Run `./boardstudy product build "<dir>" --exam "..." --grade "..." --with-previews --emit-mcp`.
     c) Remember strict storage separation: paid ZIPs -> protected `woocommerce_uploads/`; free demo PDFs & covers/previews -> public FileBird media.
     d) Create WooCommerce product as `draft` via `wp_rest_write` (`/wc/v3/products`) and record result URL in the Sheet.
   - `update_text`:
     a) Read the target post via `wp_get_post`.
     b) Apply the requested edit from `instructions` safely using `wp_replace_in_post` (`field: "post_content"|"post_excerpt"|"post_title"`).
     c) Clear cache ONLY for that post via `wp_clear_cache(scope="posts", post_ids=[<id>])` (never wipe full site cache unless explicitly asked).
     d) Set `status = done` and record summary in `notes`.
   - `download_and_store`:
     a) Download file from `drive_source`, convert images to optimized WebP if requested, upload via `wp_upload_media` with descriptive alt text.
     b) Assign to `filebird_folder_id` via `/filebird/v1/assign-folder` (`folderId`).
     c) Set `status = done` and write the WordPress `source_url` to `result_url`.
   - `site_audit`:
     a) Pull recent posts & Rank Math SEO data via MCP, cross-check `/download/` links against `/wc/store/v1/products`, and log issues in `notes` (or an `Audit` tab).
   - `custom`:
     a) Carefully execute `instructions`. If an action is destructive (delete/trash/bulk unpublish/pricing change without explicit target), DO NOT execute — set `status = needs_review` and explain what confirmation is needed.
5. On any error, set `status = error` with the exact error in `notes` and move to the next row.
6. End with a concise summary table of rows processed, draft preview links created, and any items needing human review.
```

---

## 4. Automation 2 — BoardStudy Comment Triage (Every 3 Days, 100% AI-Only)

- **Suggested schedule:** `CRON_TZ=Asia/Kolkata 0 10 */3 * *` (every 3 days at 10:00 AM IST)
- **Copy-paste prompt:**

```text
Run BoardStudy automated comment triage for the last 3 days on boardstudy.in.
1) Call wordpress/wp_list_comments with status='hold', per_page=100, orderby='date_gmt', order='desc', include_details=true, and `after` set to 3 days ago (ISO 8601).
2) Save the returned JSON to a temp file and run `./boardstudy comments-triage --from-json <file> --since-days 3 --emit-mcp`.
3) Mark every ID in `calls` with action='spam' via wordpress/wp_bulk_moderate_comments (never reply to spam).
4) For every item in `needs_ai_reply`, call wordpress/wp_get_post to read its parent post context, then write a UNIQUE, real AI, human-sounding reply (NO templates, zero AI fluff, matching English/Hindi/Hinglish, academically accurate, never asking for email/phone) and post it via wordpress/wp_reply_to_comment with approve_parent=true.
5) Never approve or reply to `hold_pii`, `hold_privacy`, `hold_support`, `noise`, or `hold_manual` items.
6) Return a compact summary table of spam marked, AI replies posted (with comment links), and held items.
```

---

## 5. Safety Guardrails Built In
- **Draft-only creation** for all new posts & products (`GEMINI.md` + `post_assembler.py` + `audit_post.py`).
- **Single-post cache purge** (`wp_clear_cache(scope="posts", post_ids=[...])`) instead of full-site cache wipes.
- **No PII/spam auto-replies** in comment triage (`hold_pii`, `hold_privacy`, `hold_support`).
- **Row locking** (`pending → in_progress`) in Google Sheets prevents overlapping cloud runs from repeating work.
