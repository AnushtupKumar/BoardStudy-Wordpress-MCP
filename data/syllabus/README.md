# Curated Local Syllabus Topics (`data/syllabus/*.json`)

Optional human-authored chapter topic indexes used by `scripts/metadata_extractor.py`
to keep `topics_summary` accurate on scanned/handwritten notes with **zero AI tokens**
and **zero AI-written prose**.

Drop any `.json` file in this folder using a list of chapter objects:

```json
[
  {
    "grade": "Class 10",
    "subject": "Maths",
    "chapter_num": "15",
    "chapter": "Probability",
    "topics": [
      "Experimental and Theoretical Probability",
      "Elementary Events",
      "Complementary Events",
      "Sure and Impossible Events"
    ]
  }
]
```
