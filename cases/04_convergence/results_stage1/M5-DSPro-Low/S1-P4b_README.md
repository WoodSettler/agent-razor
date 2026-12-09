# drift

**Catch hidden config drift before your teammates clone the repo and hit a wall.**

`drift` is a tiny, single-binary CLI for indie developers and small teams. It does exactly one thing: right before you commit, it diffs the config and environment variables that work on *your* machine against what your repo tells everyone else to use (`.env.example`, `README`, and friends) — and flags the "works on my machine, breaks everywhere else" gaps before they ship.

---

## The problem

You add `DATABASE_URL` to your `.env`, wire up a new third-party API key, or point a service at a port that only exists on your laptop. Your code runs fine locally. You push. Someone clones it, copies `.env.example`, runs `npm start` — and gets a cryptic crash, three hours in.

The bug isn't in the code. It's in the gap between your local reality and your repo's documented contract. `drift` closes that gap at the cheapest possible moment: *before commit*.

## What it does

Run it in your project root. `drift` compares:

- the environment variables / config that are actually set and used locally
- against the "public" contract in your repo — `.env.example`, `README`, and other convention files

and reports every entry that exists on one side but not the other.

## Install

```sh
go install github.com/woodsettler/drift@latest
```

Requires Go 1.21+.

## Usage

```sh
cd your-project
drift
```

That's it. No subcommands, no flags, no config file.

### Exit codes

| Code | Meaning |
|------|---------|
| `0`  | No drift — your local config matches the repo's documented contract |
| `1`  | Drift detected — see the report |

This makes `drift` drop straight into a pre-commit hook or CI step:

```sh
drift && git commit  # or: drift || exit 1
```

## Example

```
$ drift

drift found 3 issue(s):

1. DATABASE_URL
   └─ set in your environment, but missing from .env.example
2. STRIPE_WEBHOOK_SECRET
   └─ set in your environment, but missing from .env.example
3. API_PORT
   └─ referenced in README, but not set in your environment

fix these before you commit → exit 1
```

## What counts as drift

- A secret/key/endpoint you rely on locally but never told anyone else about
- A variable in `.env.example` you changed locally but forgot to sync back
- A value in your `README` that no longer matches how the app actually boots
- A config entry required at runtime but never documented anywhere in the repo

## Why a local tool, not just CI?

CI catches drift *after* someone else already burned time reproducing it. `drift` runs on your machine, in seconds, at the moment you're about to create the problem — before the bad commit exists.

## Non-goals

`drift` does **not** manage secrets, validate `.env` syntax, or sync config across machines. It only surfaces the *diff* between your local setup and your repo's documented contract. One job, done fast, done quietly.

## License

[MIT](LICENSE)
