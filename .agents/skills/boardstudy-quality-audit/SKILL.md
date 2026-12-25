---
name: boardstudy-quality-audit
description: >-
  Audits BoardStudy WordPress posts and payloads against anti-AI standards, Rank Math SEO requirements,
  permalink conventions, math formula accuracy, and image alt tags before publication on boardstudy.in.
---

# BoardStudy Quality Audit & Compliance Runbook

Use this skill to audit post payloads, draft articles, or published posts before and after deployment on BoardStudy (`boardstudy.in`).

---

## 1. Automated Pre-Publish Audit Engine

Run the audit tool against the JSON payload (supports `--json` for machine parsing and **exits with code `1`** if any BLOCKER fails):

```bash
./boardstudy audit path/to/post_payload.json
./boardstudy audit path/to/post_payload.json --json
```

| Check | Requirement | Severity |
| :--- | :--- | :--- |
| **Draft Status** | `status` must be `draft` (unless `--allow-publish` is explicitly passed). | **BLOCKER** |
| **Permalink (Slug)** | Non-empty, no spelling typos (`circle` vs `circel`), no class/grade mismatches. | **BLOCKER** |
| **Anti-AI Voice** | Zero generic AI phrasing (*"in this fast-paced..."*, *"delve into"*, *"embark on"*). | **BLOCKER** |
| **Rank Math TOC Block** | Must include `<!-- wp:rank-math/toc-block ... /-->`. | **BLOCKER** |
| **Intro Paragraphs** | Exactly 2 paragraph blocks before the Rank Math TOC. | **BLOCKER** |
| **Spectra Gallery** | Complete alt tags, zero placeholder `id: 0` or empty URLs, no duplicate IDs. | **BLOCKER** (alts/placeholders) / **WARNING** (missing/dupes) |
| **Math Block Accuracy** | Valid identities, zero `&amp;amp;` double-escapes, zero raw LaTeX inside `<p>` tags. | **BLOCKER** |
| **SEO Metadata** | `excerpt` (or `post_excerpt`), `meta.rank_math_focus_keyword`, `meta.rank_math_description`, `featured_media`, `meta.related_product`. | **WARNING** |

---

## 2. Live Media Verification

Verify media health on an existing published post:
```bash
./boardstudy media post <post_id>
```
Ensure `all_images_have_alt` is `true` and the featured banner is present.

---

## 3. Interpreting Audit Reports

`audit_post.py` prints a 0–100 score and structured PASS/FAIL breakdown:
- **Exit code `0`**: All blockers passed (review any warnings before editorial approval).
- **Exit code `1`**: One or more blockers failed — fix all reported `BLOCKERS` and re-run `./boardstudy audit`.
- **Exit code `2`**: Input file not found.
