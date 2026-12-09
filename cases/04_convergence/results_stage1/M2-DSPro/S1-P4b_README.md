# drift

**Catch config drift before your teammates do.**

`drift` is a tiny single-binary CLI for solo developers. It answers one question right before you commit:

> Does my `.env.example` / `README.md` actually describe what my code needs to run?

You've run locally for weeks with a `.env` full of secrets and extra keys. The repo's `.env.example` hasn't been touched since the first commit. The next person to clone will `cp .env.example .env`, hit a missing `DATABASE_URL`, and lose an hour to stack-trace archaeology. `drift` finds that gap in one command.

## The problem

"It works on my machine" is almost always a config problem. Between your working environment and the `.env.example` you hand to contributors, variables silently diverge:

- You add `REDIS_URL` to your local `.env`, the app now depends on it, but you never add it to `.env.example`.
- You switch services and update `README.md`'s setup steps, but forget the new `STRIPE_WEBHOOK_SECRET` the app reads.
- You reference `S3_BUCKET` in code, but it lives only in your shell profile, not in any committed file.

`drift` diffs the configuration your project *actually uses* against the configuration you've *told other people about* — and reports the mismatch before it ships.

## Install

Requires the Go toolchain.

```bash
go install github.com/woodsettler/drift@latest
```

## Usage

From your project root:

```bash
drift
```

No subcommands. No flags. No config file. Run it where your local config and your `.env.example` / `README.md` live.

**Exit codes**

| Code | Meaning |
| ---- | ------- |
| `0`  | No drift — your docs match what you run |
| `1`  | Drift found — fix it before you commit |

Because `drift` only ever returns `0` or `1`, it drops straight into a pre-commit or pre-push hook.

## What it checks

1. **Your local working configuration** — the variables your project actually consumes (`.env`, `.env.local`, and your shell environment). This is the source of truth for "what it needs to run."
2. **Your committed documentation** — `.env.example` and `README.md`. This is the source of truth for "what you tell everyone else."

`drift` then reports every variable the project needs that isn't documented anywhere.

### Example

```text
$ drift

✗ drift detected — 2 keys work locally but aren't documented

  .env.example
    - STRIPE_WEBHOOK_SECRET   (in .env, missing from .env.example)

  README.md
    - REDIS_URL               (in .env, not mentioned in README)

Fix these before you commit, or the next clone will crash.
```

## Pre-commit hook

`drift` is meant to be run by hand, but you can make it automatic:

```sh
# .git/hooks/pre-commit
#!/bin/sh
drift || exit 1
```

## Why single binary, why no config

`drift` is deliberately small. One job, one pass, two possible exit codes. No daemon, no config file, no dependency on your stack. If you outgrow it, it's trivially replaceable.

## License

MIT
