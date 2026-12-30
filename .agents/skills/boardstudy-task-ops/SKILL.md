---
name: boardstudy-task-ops
description: >-
  Orchestrates BoardStudy task automation at human-level quality using a 3-role
  Planner -> Executor -> Reviewer workflow, deliverable-specific Definition of Done
  rubrics, Revision Feedback learning, Resume Queue draining, and pre-flight capability checks.
---

# BoardStudy Task Operations & Human-Level Execution Runbook

Use this skill whenever running scheduled or ad-hoc task sheet automations for **BoardStudy** (`boardstudy.in`). Its goal is to prevent thin, "looks-done" outputs and force every deliverable to meet real editorial standards.

---

## 1. Mandatory Pre-Flight Checklist (Step 0)

Before starting heavy work on any run:

1. **Read the Editorial Playbook:** Read [editorial_playbook.md](../../../data/editorial_playbook.md) so past corrections and taste standards guide this run.
2. **Check Resume Queue:** Run `./boardstudy queue --json` to see:
   - Unfinished `source_files` with `status='pending'` (e.g., partial board paper uploads)
   - Unfinished `task_context` rows with non-empty `remaining_task`
   - Deduplicated unqueued `audit_findings`
3. **Check Feedback Loop:** When reading the Task Sheet, read the last 5 rows with `Status = Needs Revision` or `Review Feedback` populated. Never repeat a mistake already flagged there.
4. **Verify Required Write Permissions Early:** Before investing 5+ minutes researching or building, confirm the needed MCP/plugin tools (`gsheets`, `gdrive`, `wordpress`, `firecrawl`) are available and authenticated. If a required write permission is denied, **fail loudly right away** in the run summary and `Update / Notes` instead of silently leaving manual cleanup behind.

---

## 2. The 3-Role Execution Loop (Never Skip Review)

For every non-trivial task (`WP Draft Post`, `Drive PDF Pack`, `Google Doc Report`, `Product Bundle`, `Research + Download`), run three distinct mental/subagent passes:

### Role A — Planner
- Classify the task into one of the `Deliverable Type` values below.
- Pull context from `Sheet1`, `'AI Context'`, `./boardstudy queue`, and `./boardstudy db search "<topic>"`.
- Write a concrete **Definition of Done (DoD)** checklist (3–6 measurable items) *before* executing.
- If the task is ambiguous or destructive (deleting content, changing live prices, missing required file/link), stop and set `Status = Needs Help` with one clear plain-English question.

### Role B — Executor
- Perform the actual work using `./boardstudy`, WordPress MCP, Firecrawl, Drive, and Sheets.
- **No "Optional" shortcuts:** Never stop at listing URLs and write *"Optional: download PDFs"* when direct HTTP-200 PDFs exist and downloading them is safe and in scope. Push the deliverable to usable completion.
- Use parallel subagents (`invoke_subagent`) or `./boardstudy batch` when processing 3+ chapters, sources, or PDFs.
- Complete the full scoped queue in the current run when feasible; only pause with exact `completed_task` and `remaining_task` logged if blocked by rate limits, missing inputs, or tool/context limits so the next tick resumes cleanly.

### Role C — Independent Reviewer (Mandatory Subagent Gate)
Before setting `Status = Ready to Review` or `Done`, spawn a **separate subagent** via `invoke_subagent` (Role: `QA Deliverable Reviewer`) to verify the actual produced artifact against every DoD item:
- Are all chapters/subjects accounted for, or are missing ones explicitly listed in `remaining_task`?
- Did we verify HTTP status / file integrity (`%PDF` header, readable text, non-blank contact sheet) instead of trusting filenames or search snippets?
- Does every WordPress post payload pass `./boardstudy audit` with **0 blockers** and remain in **`draft`** status?
- Did we check `data/editorial_playbook.md` rules and past `Review Feedback` notes?
- If **any** mandatory DoD item fails, send it back to Executor to fix before marking `Ready to Review`.

---

## 3. Deliverable-Specific Definition of Done (DoD) Rubrics

### `WP Draft Post`
- [ ] Source acquired and converted to PDF:
  - For **Google Docs** (`application/vnd.google-apps.document`), export directly via `gdrive readonly export <doc_id> <out>.pdf --format pdf` (skips unnecessary `.docx` round-trip and preserves Devanagari/tables).
  - For **raw `.docx`** files, download and convert to PDF first (e.g., LibreOffice headless) before rendering.
  - Check via `./boardstudy extract` (title, grade, subject, chapter, medium confirmed).
- [ ] `./boardstudy pipeline` (or `./boardstudy process` + `./boardstudy preview`) run cleanly; `preview_grid.webp` visually inspected for blank, rotated, garbled, or wrong-medium pages. Delete any orphaned blank-page uploads from WP Media Library if excluded from the gallery.
- [ ] Featured banner (1200×675 HD, zero grid lines) visually inspected: zero tofu boxes (`□`), zero truncated titles, accurate `NCERT SOLUTIONS` vs. `NCERT NOTES` label, and real rendered Page 1 preview (do **not** ship default hardcoded wrong-formula card from `banner_generator.py`).
- [ ] All WebP pages + banner uploaded in parallel via REST API (`./boardstudy upload --manifest ... --workers 4 --filebird-folder <folder_id>`, 100% alt text; load `.env` safely if bash doesn't auto-export it; if `media mkdir` hits `401`, use MCP `wp_rest_write` POST `/filebird/v1/new-folder`; fallback to MCP `wp_upload_media` only if `.env` is missing).
- [ ] Live WooCommerce `related_product` URL and price verified via `/wc/store/v1/products` (or `wp_acf_update_fields`). If no matching product exists yet, note it explicitly in `Update / Notes`.
- [ ] `./boardstudy audit <payload>.json` exits 0 (**0 blockers**), status is `draft`.
- [ ] **Live render check:** For Spectra `wp:uagb/image-gallery`, ALWAYS set `"readyToRender": true` and `"classMigrate": true` (plus `subtype`/`link`/`sizes.full.width`/`height`/`orientation` on each `mediaGallery` item, zero border widths). After creating/updating the post, read back `content.rendered` via `GET /wp/v2/posts/<id>?context=edit` (or `wp_get_post_full`) and confirm `<img` count == expected page count and `spectra-image-gallery` is present.
- [ ] Preview link generated (`wp_create_preview_link`), saved in `created_post.json`, and placed in `Result Link`.
- [ ] Run summary explicitly states the conversion chain performed (e.g., Google Doc → PDF export → WebP render → REST upload → draft post).

### `Drive PDF Pack`
- [ ] Sources verified via `./boardstudy db sources` first; known `blocked_cloudflare` / `redirect_broken` sites skipped.
- [ ] Direct PDFs downloaded locally via `./boardstudy fetch download` (verifying `%PDF` magic bytes and non-trivial file size).
- [ ] Files uploaded to the target Drive folder with clean, consistent filenames.
- [ ] Every uploaded file recorded via `./boardstudy db mark-uploaded` with its Drive file ID and folder ID.
- [ ] Remaining pending files recorded cleanly in `'AI Context'` and `task_context`.

### `Research + Download` / `Google Doc Report`
- [ ] Every direct link checked via `./boardstudy verify-links --file <links_or_doc.md> --json` (no guessing, no dead 404/Cloudflare links presented as working).
- [ ] Direct downloadable PDFs downloaded to Drive and indexed via `./boardstudy vault ingest` (do not stop at a link dump).
- [ ] Organized cleanly by class/subject/chapter with tables showing status (Direct PDF / Hub / Blocked), medium (English/Hindi), and Drive link.
- [ ] Zero duplicate entries against `./boardstudy db search "<topic>"`.

### `Product Bundle`
- [ ] `./boardstudy product build --with-previews --emit-mcp` completed with 1050×1050 cover (zero grid lines, strong contrast).
- [ ] 3 visually rich 900×1282 WebP preview pages selected (no blank pages or pure cover pages) + free demo PDF included.
- [ ] Paid ZIP placed in protected `woocommerce_uploads/`; public cover/previews placed in FileBird.
- [ ] WooCommerce product created strictly as `draft` with chapter index table and Rank Math SEO meta.

### `Site Fix`
- [ ] Read target post first with `wp_get_post` / `wp_get_post_meta`.
- [ ] Apply minimal targeted fix via `wp_replace_in_post` or `wp_update_post_meta`.
- [ ] Purge cache **only for that post** (`wp_clear_cache(scope="posts", post_ids=[<id>])`).
- [ ] Verify the updated field reads back cleanly.

### `YouTube Study Pack`
- [ ] Pre-flight: Run `./boardstudy aistudio run --launch-chrome --check-chrome` to connect to the dedicated automation Chrome profile (`~/.config/boardstudy-chrome`, port `9222`, no repeated `chrome://inspect` approval prompts). Only set `Status = Needs Help` if that profile is not yet signed in to Google AI Studio (never bypass Google sign-in).
- [ ] Run extraction one video at a time using `./boardstudy aistudio run --launch-chrome --playlist <playlist.json> --outdir <dir>` (uses `Clipboard.prototype` + `execCommand` hook on AI Studio's `Copy as markdown` button; zero DOM `innerText` fallback).
- [ ] Run `./boardstudy aistudio audit-md --dir <dir>` and confirm **0 failures** (every file has `# ` H1 heading, `$` LaTeX for math/science, `< 3000` lines, and no broken multi-line KaTeX artifacts).
- [ ] If any video returns empty or hits a recitation block, retry with paraphrased wording (or split long 4h+ videos into 2 turns) and re-run `audit-md`.
- [ ] Record exact completed vs. remaining video indices in the playlist JSON and `'AI Context'`.

---

## 4. Recommended Model Tiering

| Step / Automation | Recommended Model | Why |
| :--- | :--- | :--- |
| **Drive / Sheet polling, dedup checks, comment spam filtering** | `flash_lite` or `flash` | Fast, low cost, deterministic routing. |
| PDF extraction, link verification, batch formatting | `flash` | Good balance of speed and structured execution. |
| Task planning, open-ended research, editorial writing, QA review | `pro` | Dramatically better judgment, completeness, and self-critique. |

---

## 5. Status Lifecycle

| Status | Meaning |
| :--- | :--- |
| `Example` | Template row — always ignored. |
| `To Do` | Ready for pickup by the automation. |
| `Working` | Locked by the current run (set immediately before editing anything). |
| `Needs Revision` | Human reviewed and rejected — read `Review Feedback`, fix, and re-run **before** new `Low`/`Normal` tasks. |
| `Ready to Review` | Completed & passed Reviewer DoD gate; draft/preview link ready for human sign-off. |
| `Done` | Fully complete (no human review required, or human approved). |
| `Needs Help` | Blocked by ambiguity, destructive request, or missing permission (plain-English question in `Update / Notes`). |
