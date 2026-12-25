---
name: boardstudy-human-voice
description: >-
  Enforces BoardStudy's authentic human copywriting voice, tone guidelines, and category routing rules
  on boardstudy.in. Uses scripts/templates.py as the single source of truth to prevent drift and AI fluff.
---

# BoardStudy Human Voice & Copywriting Runbook

> [!IMPORTANT]
> **Strict Anti-AI Voice Mandate:** Never publish generic AI-generated prose (e.g., *"In this fast-paced digital age..."*, *"delve into"*, *"embark on a journey"*, *"tapestry"*, *"game-changer"*).
> The canonical intro and excerpt templates live in [`scripts/templates.py`](file:///home/anushtup/Projects/BoardStudy%20Wordpress/scripts/templates.py) — always fetch them via CLI rather than paraphrasing from memory.

---

## 1. Intro Section Architecture

Every study post starts with **exactly 2 introductory paragraphs** followed immediately by the Rank Math Table of Contents:

1. **Paragraph 1 (Hook & Motivation):** Category-matched human phrasing from `scripts/templates.py`.
2. **Paragraph 2 (Chapter-Specific Value):** Accurate concepts/topics for *this exact chapter* via `--topics`. Never copy unrelated chapter text.
3. **Rank Math TOC:** `<!-- wp:rank-math/toc-block {"title":"Table of Contents"} /-->`

---

## 2. Supported Categories (Single Source of Truth: `data/categories.json`)

| Category Label | Term ID | Routing Key in `templates.py` |
| :--- | :---: | :--- |
| Notes (CBSE) | `69` | `Notes (CBSE)` (Patterns A1–A6: Class 9/10/11/12 Maths, Chem, Phy, Bio, Sci) |
| Notes (Hindi Medium) | `5` | `Notes (Hindi)` (Patterns B1–B2: Class 10/11/12 Hindi Medium) |
| NCERT Solutions (English) | `1011` | `Solutions (English)` |
| NCERT Solutions (Hindi Medium) | `691` | `Solution (Hindi)` |
| Previous Year Questions (PYQ) | `977` | `PYQ` (English & Hindi) |
| NEET Notes | `346` | `NEET Notes` |
| Bihar Board | `97` | `Bihar Board` |

---

## 3. CLI Usage & Verification

Generate exact copy directly from `scripts/templates.py`:
```bash
./boardstudy template \
  --category "Notes (CBSE)" \
  --grade "Class 10" \
  --subject "Maths" \
  --chapter-num 14 \
  --chapter "Probability" \
  --topics "classical probability, complementary events, sure and impossible events" \
  --json
```

Verify compliance (intro count = 2, zero AI red flags, excerpt configured):
```bash
./boardstudy audit post_payload.json --json
```
