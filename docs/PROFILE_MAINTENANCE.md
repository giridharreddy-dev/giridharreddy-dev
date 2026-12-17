# GitHub Profile Maintenance & Validation

This repository hosts the GitHub profile README (`README.md`) for `giridharreddy-dev`.

## Automated Checks

Markdown hygiene, link validity, heading hierarchy, table column counts, HTTPS URLs, and duplicate-link prevention are enforced locally and in GitHub Actions (`.github/workflows/check.yml`) via:
- `scripts/check_readme.py`
- `tests/test_check_readme.py`

Run locally:
```powershell
python -m unittest discover -s tests -v
python scripts/check_readme.py
```

## Guidelines Kept Outside Profile `README.md`

- Keep only the high-level bio, focus areas, featured project table with repository/demo links, and contact links on the profile README so the GitHub profile stays scannable.
- Detailed architecture notes, setup instructions, and security audits belong inside each individual project repository (`docs/`).
