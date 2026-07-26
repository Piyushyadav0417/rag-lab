# Python Knowledge Base

Curated PDF corpus for RAG (Retrieval-Augmented Generation) experiments.

## Layout

| Directory     | Contents                                      |
|---------------|-----------------------------------------------|
| `books/`      | Full-length Python textbooks                  |
| `docs/`       | Official Python documentation (PDF)           |
| `articles/`   | Focused topic guides (PEPs)                   |
| `cheatsheets/`| Quick-reference sheets                        |
| `metadata/`   | Source catalog (`sources.json`)               |

## Setup

From the project root:

```bash
python scripts/download_knowledge_base.py
python scripts/verify_downloads.py
python scripts/generate_metadata.py
```

## Sources

All download URLs and licenses are recorded in `metadata/sources.json`.
Official Python docs are extracted from the [Python 3.12 documentation PDF archive](https://docs.python.org/3/download.html).
