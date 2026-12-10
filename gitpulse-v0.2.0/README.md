<div align="center">

# GitPulse

**An auditable heartbeat for your GitHub repositories.**

[![Version](https://img.shields.io/badge/version-0.2.0-2ea043)](CHANGELOG.md)
[![Python](https://img.shields.io/badge/python-3.10%2B-3776ab?logo=python&logoColor=white)](pyproject.toml)
[![License](https://img.shields.io/badge/license-MIT-64748b)](LICENSE)

One automated maintenance record per day. No external service. No invented history.

</div>

![GitPulse automated maintenance dashboard](.gitpulse/dashboard.svg)

> This dashboard shows automated maintenance records, not human coding activity.

GitPulse checks your repository, records the result in a hash-linked ledger, and publishes a small dashboard using GitHub Actions. It runs in the cloud even when your computer is off. Eligible automated commits may also appear on your GitHub contribution graph.

## Features

| Feature | Behavior |
| --- | --- |
| Daily heartbeat | At most one entry per calendar day, using your configured timezone. |
| Resilient scheduler | Three scheduled opportunities daily; redundant runs are no-ops. |
| Safe publishing | Serialized workflows, bounded push retries, no force push. |
| Integrity verification | SHA-256 chain detects inconsistent or accidentally altered ledger records. |
| Maintenance dashboard | SVG heatmap, current streak, longest streak and recorded days. |
| Repository checks | Unit tests, Git whitespace check and recorded HEAD commit. |
| Portable CLI | Record, preview, verify, status and report commands. |
| Minimal privileges | Built-in Actions token; no personal access token required. |

## Quick start

1. Create a **new standalone repository** on your own GitHub account. Upload this project's contents to its default branch, including the hidden `.github` and `.gitpulse` directories. Do not fork another project.
2. In your GitHub account's **Settings → Emails**, copy your GitHub-provided noreply email address.
3. In the new repository, open **Settings → Secrets and variables → Actions → Variables**. Add `PULSE_AUTHOR_EMAIL` with your own address. The workflow rejects a GitHub noreply address containing a different username from the repository owner.
4. Open **Actions → Repository heartbeat → Run workflow** on the default branch. Select **dry_run** first to preview, then run again without it to publish the first heartbeat.
5. Confirm the new automated commit and dashboard. Scheduled runs occur at 07:17, 15:17 and 23:17 UTC.

The repository needs GitHub Actions enabled and a default branch that permits the workflow token to push. The job explicitly requests `contents: write`. No pull request approval permission is required.

### Configuration

| Repository Actions variable | Default | Description |
| --- | --- | --- |
| `PULSE_AUTHOR_EMAIL` | Required for publishing | Your verified account email; prefer GitHub's noreply address. |
| `PULSE_TIMEZONE` | `UTC` | IANA timezone, e.g. `Europe/Madrid`. |

The schedule stays in UTC; timezone controls day boundaries and duplicate detection. UTC is recommended for predictable contribution attribution. Changing timezone can temporarily cause a backward-day validation error; the tool never rewrites old days. Disable the **Repository heartbeat** workflow to pause automation.

## CLI

Use Python 3.10+ and Git from the repository root. Linux normally includes system timezone data. On systems without IANA timezone data, install `tzdata` (the optional package installation below handles Windows).

```bash
python -m gitpulse --version
python -m gitpulse status
python -m gitpulse verify
python -m gitpulse record --dry-run --timezone Europe/Madrid
python -m gitpulse report --output dashboard.svg
python -m unittest discover -s tests -v
```

Optional installation into an isolated environment:

```bash
python -m pip install .
gitpulse status
```

The CLI does not commit or push. `record` writes the ledger locally unless `--dry-run` is supplied. `--state PATH` (before the subcommand) selects an alternative ledger. Serialize local writers; the workflow already enforces concurrency. `scripts/heartbeat.sh` is designed only for a disposable Actions checkout and refuses ordinary local execution.

## How it works

```mermaid
flowchart LR
  A[Scheduled or manual run] --> B[Repository tests]
  B --> C[Verify ledger]
  C --> D{Day recorded?}
  D -->|Yes| E[No changes]
  D -->|No| F[Record Git snapshot]
  F --> G[Link SHA-256 hash]
  G --> H[Render dashboard]
  H --> I[Explicit automation commit]
  I --> J[Push with bounded retries]
```

The ledger is a JSON document with schema version 2. Each record contains the real recording date, timezone, timestamp, source label, Git snapshot, previous record hash and current record hash. The hash chain is **not a digital signature**: someone who can rewrite the entire ledger can recompute it. Git history can provide an independent comparison point. See [ledger format](docs/ledger.md).

## Troubleshooting

| Symptom | Action |
| --- | --- |
| Email missing or mismatched | Set `PULSE_AUTHOR_EMAIL` using the account that owns the new repository. |
| Push denied | Check Actions policy and default branch rules. Do not disable necessary protections just to create a heartbeat. |
| No new commit today | The daily record may already exist; inspect `gitpulse status`. |
| Dashboard or ledger fails validation | Inspect the ledger and Git history; do not silently regenerate hashes. |
| Scheduled run missing | Check the Actions tab. Scheduled workflows can be delayed, dropped or disabled by GitHub. |
| Contribution graph stays gray | Verify author email, eligible branch, account attribution and contribution visibility. |

## Transparency and limits

GitPulse labels automated commits in both the ledger and commit message. It does not backdate commits, fill missing days, or claim that automation is human work. GitHub determines contribution attribution, workflow availability and scheduling. A continuous green graph is not guaranteed. The health checks are deliberately limited, not a complete security audit. See the [contribution reference](https://docs.github.com/en/account-and-profile/reference/profile-contributions-reference) and [schedule reference](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule).

This version uses a fresh schema 2 ledger and does not migrate schema 1 histories. It is intended for a new repository.

## Contributing

Read [CONTRIBUTING.md](CONTRIBUTING.md), [SECURITY.md](SECURITY.md) and [CHANGELOG.md](CHANGELOG.md). Ideas, tests and portability fixes are welcome.

Released under the [MIT license](LICENSE).
