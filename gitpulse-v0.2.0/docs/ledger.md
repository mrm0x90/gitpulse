# Ledger format — schema 2

The ledger is stored at `.gitpulse/heartbeats.json`. The root is an object containing `schema: 2` and a `heartbeats` array in increasing date order. The empty ledger is valid.

Each record has exactly these keys:

| Key | Meaning |
| --- | --- |
| date | ISO 8601 local date, YYYY-MM-DD |
| timezone | IANA timezone used at recording time |
| recorded_at | Offset-aware ISO 8601 timestamp |
| source | Literal `automated-heartbeat` |
| checks | Object containing the repository snapshot |
| previous_sha256 | Previous record digest, or 64 zeroes for genesis |
| sha256 | SHA-256 digest of the canonical record excluding `sha256` |

Canonical encoding: UTF-8 JSON, sorted keys, separators `,` and `:`, no ASCII escaping, no NaN or Infinity. No trailing newline is included in the hash input. The first entry links to the genesis value. Every later entry links to its predecessor. Records may not share dates or be inserted retroactively.

`gitpulse verify` checks schema, ordering, timestamp consistency, source and digest links. It cannot independently establish whether the recorded checks actually ran or prevent a full rewrite of the ledger. A trusted external digest or trusted Git history is needed for stronger provenance.
