# drift

[![MIT License](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

**`drift` is a single-binary CLI that catches hidden configuration drift before you commit — the settings that work on your machine but break everyone else's.**

It does one thing: compare the configuration and environment variables your local setup actually works with against what your repository tells everyone else — your `.env.example` and your README. Run it in your project root, and let the exit code decide whether the commit is safe.

```sh
go install github.com/woodsettler/drift@latest
```

---

## The bug it catches

Every project ships one of these eventually:

- You add an environment variable locally to get something working. It works. You commit the code. You never add it to `.env.example`.
- Your README documents a variable that was renamed or deleted three sprints ago.
- A new contributor clones the repo, copies `.env.example`, runs the app, and hits a failure that only exists because the working setup and the documentation disagree.

Your test suite cannot catch this, because the tests run on the one machine where it already works. `drift` is the check that closes that gap before the code lands.

## What it does

Run `drift` in your project root. It compares your working configuration and environment against the two places a newcomer looks for the truth — `.env.example` and the README — and flags the mismatches, in both directions:

- **Config nobody else can discover** — something your local setup requires that is absent from `.env.example` and the README.
- **Documentation that has drifted** — something `.env.example` or the README still describes that the working setup no longer uses.

There is no subcommand and no separate drift config to maintain. If your local setup and your repo's documentation agree, `drift` is silent and exits `0`.

## Usage

```sh
cd path/to/your-project
drift
```

Run it from the project root. Exit codes:

| Code | Meaning |
| --- | --- |
| `0` | No drift — your local configuration and the repo's documentation agree. |
| `1` | Drift detected — something works locally that the repo doesn't tell others about, or the documentation describes something the setup no longer uses. |

The exit code is the interface. `drift` is built to be driven by machines first, so any CI step, git hook, or coding agent can branch on it without parsing output.

## Wire it into the commit flow

As a pre-commit hook:

```sh
# .git/hooks/pre-commit — remember to: chmod +x .git/hooks/pre-commit
drift || { echo "config drift: update .env.example or the README"; exit 1; }
```

Or as a CI job:

```yaml
# .github/workflows/drift.yml
name: drift
on: [push, pull_request]

jobs:
  drift:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-go@v5
        with:
          go-version: 'stable'
      - run: go install github.com/woodsettler/drift@latest
      - run: drift
```

## Install

```sh
go install github.com/woodsettler/drift@latest
```

Requires a Go toolchain.
<!-- TODO before publishing: state the minimum supported Go version. -->

## Non-goals

`drift` reports drift; it does nothing else.

- It is not a secrets manager and not a deployment tool.
- It is not a replacement for your dotenv loader.
- It will not fix your `.env.example` for you — the point is to know before you push.

## License

MIT. See [LICENSE](LICENSE).
