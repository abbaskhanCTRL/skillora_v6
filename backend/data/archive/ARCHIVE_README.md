# Legacy SQLite Archive (`skillora_v5.db.legacy.bak`)

- **Original path:** `backend/data/skillora_v5.db`
- **Archived path:** `backend/data/archive/skillora_v5.db.legacy.bak`
- **SHA-256:** `45e51f6bc501507d1e28c8d467db01303244b4c32a8d8bfcd7f8d01cfc116cc3`
- **Size:** `237,568` bytes

## Proof of Non-Use
- Static codebase scan across `backend/` confirmed zero Python modules open or reference `skillora_v5.db` or SQLite connections.
- `backend/app/core/config.py` and `backend/app/core/database.py` enforce PostgreSQL-only DSNs (`postgresql+psycopg://...`) and raise errors on any `sqlite` scheme.
- Table row inspection prior to archiving confirmed the file held only 1 legacy synthetic test fixture (`Test Engineering Org`, `pasted_resume.txt`, `Lead Backend Python Engineer` at `NextGen Systems`).

## Handling
The file was copied, checksum-verified (`sha256` match), and renamed outside `.db` under `backend/data/archive/` so no tool or startup process can mistake it for an active database while preserving the full backup.

