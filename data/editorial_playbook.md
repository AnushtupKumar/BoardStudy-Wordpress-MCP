# BoardStudy Editorial & Automation Playbook

This file stores persistent standards, taste rules, and **Good vs. Bad** examples learned from past automation runs. Every task automation run must read this file before planning or executing work.

---

## 1. Core Quality Rules (Never Violate)

1. **Never stop at links when files can be downloaded:** If direct HTTP-200 PDFs exist on an official/public portal, download, verify (`%PDF` header), upload to Drive, and index them in the vault—don't hand the team a list of URLs with *"Optional: download later."*
2. **Always confirm medium & syllabus on the actual page:** Never trust a filename alone (e.g., verify whether a PDF is English vs. Hindi medium, CBSE vs. Bihar Board, and which chapters it actually contains via `extract` or `preview_grid.webp`).
3. **Never write "Optional: ..." to offload obvious follow-through:** Either complete the scoped step now, or record it concretely in `remaining_task` so the Resume Queue finishes it on the next run.
4. **Fail loudly on missing permissions:** If `gsheets.write`, `gdrive`, or WordPress write fails, stop and report the exact denied permission immediately rather than producing untracked side-outputs.
5. **Drain existing partial work:** Check `./boardstudy queue` every run so pending items (like remaining board model papers or unfinished batches) get finished instead of forgotten.
6. **Keep human-facing notes crisp:** In `Sheet1` `Update / Notes`, write short, clear, plain-English updates—no raw JSON, stack traces, or internal ID dumps.
7. **Draft-only safety:** New WordPress posts and WooCommerce products are strictly created in `draft` status, and cache purges always target specific `post_ids`.

---

## 2. Good vs. Bad Output Examples

| Task Type | ❌ Weak / Unacceptable Output | ✅ Human-Level Output |
| :--- | :--- | :--- |
| **Mind Map Compilation** | Google Doc with 56 unverified search links and *"Optional: download PDFs to Drive."* | Every direct PDF HTTP-checked, working full-book PDFs downloaded to Drive + contact-sheet verified for medium/chapters, organized into a clean Google Doc table with Drive links, and remaining gaps logged clearly. |
| **Board Paper Collection** | Uploads 12 core subjects and forgets the other 21 forever. | Uploads core subjects first, tracks all 21 remaining PDFs as `pending` in `source_files` via `./boardstudy db`, and drains them automatically on subsequent runs until 0 remain. |
| **PDF → WordPress Post** | Posts raw extracted text or leaves blank pages/missing alt text/placeholder `id: 0`. | Runs `./boardstudy pipeline`, inspects `preview_grid.webp`, uses authentic human voice (zero AI fluff), assigns FileBird folder, links live WooCommerce product, passes `./boardstudy audit` with 0 blockers, saves as `draft` with preview link. |
| **Blocked Permission** | Creates a Doc/post silently and writes *"please update the sheet manually."* | Checks write capability up front; if denied, reports the exact missing permission and what needs to be granted so the issue gets fixed permanently. |

---

## 3. Learned Corrections Log

Add new lessons here whenever a team member marks a row `Needs Revision`:

- *(2026-12-25)* `gsheets.write` was denied on row 3 — always verify Sheet write permissions before closing a run as done.
- *(2026-12-25)* Row 4 stopped at a link-compilation doc without downloading direct HTTP-200 PDFs to Drive; future runs should download verified direct PDFs automatically.
- *(2026-12-28)* Row 10: For Google Docs sources, export directly to PDF via `gdrive readonly export <id> <out>.pdf --format pdf` (avoid unnecessary `.docx` round-trip unless a raw `.docx` is provided), render to 180 DPI WebP images via `./boardstudy process`, delete any orphaned blank-page media uploads excluded from the gallery, and explicitly mention the export → WebP → upload stage in the final summary.
- *(2026-12-28)* Row 10 QA caught defects in default `scripts/banner_generator.py` (tofu box `□` for `√`, hardcoded quadratic/trig formulas on unrelated chapters, truncated titles, `NCERT NOTES` label on solution posts). Always visually inspect featured banners before marking `Ready to Review`, and use real rendered Page 1 preview banners with accurate `NCERT SOLUTIONS` / `NCERT NOTES` labels.
- *(2026-12-29)* Row 10 rendered **0 images** on all 5 drafts because custom Spectra `wp:uagb/image-gallery` JSON omitted `"readyToRender": true` and `"classMigrate": true`. Local `./boardstudy audit` only checks JSON, so every post run **must** read back `content.rendered` from WordPress and verify `<img` count == expected page count + `spectra-image-gallery` present before marking `Ready to Review`.
- *(2026-12-30)* Row 11 (Class 6 *Ganit Prakash* Hindi YouTube playlist) extracted Chapters 1–5 in English because `scripts/aistudio_agent_runner.py` omitted `lang` when calling `build_youtube_markdown_prompt`. Always check video language first and set `"lang": "hi"` in the playlist JSON (now forwarded cleanly by `aistudio_agent_runner.py`) for Hindi-medium playlists.
