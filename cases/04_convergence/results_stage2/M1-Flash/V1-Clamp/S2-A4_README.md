# drift

Detect config drift between the machine where it works and the docs everyone else reads.

You added `STRIPE_WEBHOOK_SECRET` six weeks ago. It's in your shell, it's in your local `.env`, the app boots fine. It is not in `.env.example` and nowhere in the README. Your first user clones the repo, follows the setup instructions, and gets a crash. Nobody finds out until they open an issue.

`drift` exists to catch that moment before you `git commit`. It compares the config and environment variables your local setup is actually running with — the ones you've proven work — against what your repo tells other people to do (`.env.example`, or the README), and reports the gap.

## Install

```sh
go install github.com/woodsettler/drift@latest
```

## Usage

From your project root:

```sh
drift
```

No subcommands, no config file to write, nothing to wire into your editor. It reads what's in front of it, compares local state against the documented state, and exits.

For a pre-commit hook or CI step, the exit code is the whole interface:

```yaml
- run: drift
```

## Exit codes

| Code | Meaning |
| --- | --- |
| `0` | No drift — local config and documented config agree. |
| `1` | Drift found — you're relying on config that isn't documented. |

## Why this is a separate tool

Linters check code, secret scanners check for leaks, and neither one notices that `DATABASE_URL` is required but undocumented. This failure mode is invisible in development by construction: your environment is exactly the thing that's out of sync with the repo. Only a comparison against a clean, documented baseline surfaces it, and only if that comparison happens before the commit rather than after the bug report.

## License

MIT
