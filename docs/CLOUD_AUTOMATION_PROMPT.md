# BoardStudy Cloud Automations (Antigravity Remote Agents)

This repository is ready to connect to an **Antigravity Remote Agent** via GitHub. No `.env` file is required — authentication is handled through the **WordPress MCP**, **Google Drive**, and **Google Sheets** plugins.

---

## 1. Before Pushing to GitHub

Your `.gitignore` already excludes `.env`, `.venv/`, `dist/`, `scratch/`, `processed_*/`, `JEE_Topper_Notes/`, `*.pdf`, `*.zip`, `*.webp`, and `*.mp4`.

Double-check `assets/backdrops/` — if you want the **5 lightweight reusable AI subject backdrops** (10–24 KB each, 88 KB total) included in GitHub so Cloud Automations produce the exact same banners, add this exception to `.gitignore`:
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
   - **Google Sheets** (`gsheets`) — make sure **write** access is granted during the first test run!
   - **WordPress MCP** (`wordpress`)
   - **Firecrawl** (`firecrawl`, optional for web discovery)
3. Import [`templates/task_sheet_template.csv`](../templates/task_sheet_template.csv) into a Google Sheet (`Sheet1!A1:I200`, plus `'AI Context'!A1:H200`; rows with `Status = Example` are safely ignored).
4. Create the automations below via **`/automation`**.

### Recommended Model Tiering
When creating `sidecar.json` / scheduled automations, pass `--model=` explicitly (omitting it defaults to `flash`, which causes shallow outputs):
- **Automation 1 (Task Sheet Runner):** `--model=pro` (strong planning, research completeness, and editorial judgment).
- **Automation 2 (Comment Triage):** `--model=flash` (fast deterministic spam filtering + natural replies).
- **Automation 3 (Weekly Site-Health Audit):** `--model=flash` (script-driven audit + queue dedup).

---

## 3. Automation 1 — Human-Level Task Sheet & Drive Runner (9 Columns + 3-Role Loop)

- **Suggested schedule:** `CRON_TZ=Asia/Kolkata 0 */3 * * *` (every 3 hours, or daily at 9:00 AM)
- **Columns in `Sheet1!A1:I200`:**
  `Task` | `Deliverable Type` | `File / Link` | `Quality Bar / Must Include` | `Priority` | `Status` | `Result Link` | `Update / Notes` | `Review Feedback`
  - **Deliverable Type** options: `WP Draft Post`, `Drive PDF Pack`, `Research + Download`, `Google Doc Report`, `Product Bundle`, `Site Fix`
  - **Status** options: `Example`, `To Do`, `Working`, `Needs Revision`, `Ready to Review`, `Done`, `Needs Help`
  - When a human rejects an output, set `Status = Needs Revision` and write *why* in `Review Feedback`. The next run prioritizes it and learns from it.
- **Second tab `'AI Context'!A1:H200`:** quiet technical memory (`Row` | `Last Updated` | `Task Summary` | `Source URL` | `Drive Folder ID` | `Completed Task` | `Remaining Task` | `Notes / Resume Context`).
- **Copy-paste prompt:**

```text
You are running the BoardStudy Human-Level Task Sheet & Drive Automation for boardstudy.in.
Always follow GEMINI.md, data/editorial_playbook.md, .agents/skills/boardstudy-task-ops/SKILL.md, and all relevant .agents/skills/*/SKILL.md runbooks strictly.

Inputs (update after importing templates/task_sheet_template.csv):
- Task Sheet: <YOUR_GOOGLE_SHEET_NAME_OR_ID> (tabs: Sheet1!A1:I200, 'AI Context'!A1:H200)
- Watch Drive Folder: <YOUR_DRIVE_FOLDER_NAME_OR_ID>

STEP 0 — PRE-FLIGHT CAPABILITY & MEMORY CHECK (Do Not Skip)
1. Read `data/editorial_playbook.md` and `.agents/skills/boardstudy-task-ops/SKILL.md`.
2. Run `./boardstudy queue --json` to inspect:
   - pending `source_files` (e.g. remaining board model papers waiting to be uploaded)
   - unfinished `task_context` rows with non-empty `remaining_task`
   - unqueued `audit_findings`
3. Read the ENTIRE `Sheet1!A1:I200` AND `'AI Context'!A1:H200`.
   - Read the last 5 rows with `Status = Needs Revision` or non-empty `Review Feedback` so you never repeat a mistake already flagged by a human.
4. Check required tool/write permissions up front (especially `gsheets` write, `gdrive`, `wordpress`). If a required write permission is denied, FAIL LOUDLY right away in the summary instead of silently producing untracked side-outputs.

STEP 1 — INTAKE & PRIORITIZED PICKING (Max 3 tasks/run)
5. Check Watch Drive Folder for new PDFs whose Drive file ID is NOT already in column C (`File / Link`) or column H (`Update / Notes`). Append each as:
   `Task = "Create notes post from <filename>"`, `Deliverable Type = "WP Draft Post"`, `File / Link = <drive_link>`, `Priority = Normal`, `Status = To Do`.
6. Pick up to 3 work items in this strict priority order:
   a) Rows with `Status = Needs Revision` (fix rejected work first!)
   b) Rows with `Status = To Do`, sorted by `Priority` (`Urgent` > `Normal` > `Low`)
   c) If fewer than 3 Sheet rows are queued, pull up to 1 resume batch (max 5 PDFs) from `./boardstudy queue --json` (`pending_sources` or `unfinished_tasks`).
   Ignore `Example`, `Done`, `Ready to Review`, `Working`, `Needs Help`.
7. Immediately lock each chosen Sheet row by setting `Status = Working` before editing anything.

STEP 2 — 3-ROLE EXECUTION LOOP (For EVERY chosen task)
Run three distinct passes — use `invoke_subagent` for Executor parallelism (3+ chapters/PDFs) and for an independent Reviewer check when available:

- **Role A — Planner:**
  Resolve any references to earlier rows from `Sheet1` + `'AI Context'` + `./boardstudy db search`.
  Write a concrete Definition of Done (DoD) checklist (3–6 measurable items) matching the row's `Deliverable Type` rubric in `.agents/skills/boardstudy-task-ops/SKILL.md` AND any custom `Quality Bar / Must Include` / `Review Feedback`.
  If destructive or genuinely ambiguous (deleting content, changing live prices, missing required link), STOP — set `Status = Needs Help` with one clear plain-English question in `Update / Notes`.

- **Role B — Executor:**
  Complete the deliverable to real human standard. NEVER stop at a link dump or write "Optional: download PDFs" when direct HTTP-200 PDFs exist and are safe to fetch.
  - `WP Draft Post`: Download PDF -> `./boardstudy extract` (verify title/grade/subject/medium) -> `./boardstudy pipeline` -> visually inspect `preview_grid.webp` -> upload in parallel via REST API (`./boardstudy upload --manifest ... --workers 4 --filebird-folder <folder_id>`, 100% alt text; fallback to `wp_upload_media` only if `.env` is unavailable) -> verify live product via `/wc/store/v1/products` -> create strictly as `draft` via `wp_create_post` -> set `related_product` via `wp_acf_update_fields` -> Rank Math SEO meta -> `./boardstudy audit` (0 blockers!) -> `wp_create_preview_link`.
  - Whole-folder batch: `./boardstudy batch --dir scratch/batch_<row> --grade "<grade>" --subject "<subject>" --emit-mcp`, verify contact sheets, create all posts strictly as `draft`, log completed/remaining chapters.
  - `Drive PDF Pack` / External board PDFs: Check `./boardstudy db sources` & `./boardstudy db pending` first; skip `blocked_cloudflare` / `redirect_broken` sites. Use Firecrawl for new portals, then `./boardstudy fetch links` and `./boardstudy fetch download` (verify `%PDF` magic bytes). Upload to Drive and run `./boardstudy db mark-uploaded` for each.
  - `Research + Download` / `Google Doc Report`: Verify HTTP 200 on every direct link, download working direct PDFs to Drive + `./boardstudy vault ingest`, organize into clean chapter/subject tables in the Doc with Drive links and medium labels.
  - `Product Bundle`: `./boardstudy product build --with-previews --emit-mcp` (paid ZIPs -> protected `woocommerce_uploads/`; demos/covers/previews -> public FileBird), create strictly as `draft`.
  - `Site Fix`: Read with `wp_get_post`, update with `wp_replace_in_post` or `wp_update_post_meta`, purge cache ONLY for that post (`wp_clear_cache(scope="posts", post_ids=[<id>])`), verify read-back.

- **Role C — Independent Reviewer (Quality Gate):**
  Verify the actual produced output against every DoD item, `data/editorial_playbook.md`, and any `Review Feedback`.
  - Did we miss chapters/subjects? Are any files unverified or blank? Are there audit blockers? Did we leave avoidable "optional" shortcuts?
  - If ANY mandatory DoD item fails, fix it BEFORE setting `Status = Ready to Review`.

STEP 3 — PERSIST STATE & CLOSE OUT
8. For `WP Draft Post`, `Product Bundle`, `Research + Download`, `Drive PDF Pack`, `Google Doc Report` -> set `Status = Ready to Review`, `Result Link = <preview_or_doc_or_folder_url>`, short plain-English `Update / Notes`.
   For verified `Site Fix` -> set `Status = Done`.
   For blocked/ambiguous -> set `Status = Needs Help`.
9. Append or update the entry in `'AI Context'!A:H` AND run `./boardstudy db log-task` with `Row`, `Last Updated`, `Task Summary`, `Source URL`, `Drive Folder ID`, `Completed Task`, `Remaining Task`, `Status`, and `Notes`.
10. Output a compact run report: tasks processed, DoD pass/fail notes, resume queue drained, remaining pending items, and any denied permissions.
```

---

## 3b. Automation 3 — Weekly Site-Health Auto-Fix Queue (Deduplicated via SQLite)

- **Suggested schedule:** `CRON_TZ=Asia/Kolkata 30 9 * * 1` (every Monday at 9:30 AM IST)
- **Recommended model:** `--model=flash`
- **Copy-paste prompt:**

```text
Run the BoardStudy weekly site-health audit inside `/home/anushtup/Projects/BoardStudy Wordpress`.
1) Fetch published posts from WordPress MCP (`wp_list_posts`, `status='publish'`, `per_page=100`, `context='edit'` or include content/meta/excerpt/featured_media) and save to `scratch/site_posts_export.json`.
2) Run `./boardstudy audit-site scratch/site_posts_export.json --output scratch/site_audit_report.json`.
3) Run `./boardstudy db audit-queue scratch/site_audit_report.json --max-items 5 --mark-queued --json` to deduplicate findings against SQLite `data/boardstudy_context.db` and return ONLY new high-impact issues.
4) For each returned item, append a row to `Sheet1` (`A:I`) of `BoardStudy Task Queue`:
   - `Task`: clear plain-English fix (e.g. "Fix missing alt tags on post #1234 (<slug>)")
   - `Deliverable Type`: `Site Fix`
   - `File / Link`: `https://boardstudy.in/?p=<post_id>`
   - `Quality Bar / Must Include`: `Minimal edit, clear cache for this post only, verify read-back`
   - `Priority`: `Urgent` for `critical`, `Normal` for `high`/`medium`, `Low` for `low`
   - `Status`: `To Do`
   - `Update / Notes`: short plain-English description from the audit finding
5) Return a compact summary of posts audited, total findings, and new `To Do` rows added.
```

---

## 4. Automation 2 — BoardStudy Comment Triage (Every 3 Days, 100% AI-Only)

- **Suggested schedule:** `CRON_TZ=Asia/Kolkata 0 10 */3 * *` (every 3 days at 10:00 AM IST)
- **Recommended model:** `--model=flash`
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
- **Row locking** (`To Do` / `Needs Revision` → `Working`) in Google Sheets prevents overlapping cloud runs from repeating work.
- **Independent Reviewer gate** verifies every DoD item before marking `Ready to Review`.
- **Fail-loudly permission check** catches denied MCP write tools before wasting a run.
