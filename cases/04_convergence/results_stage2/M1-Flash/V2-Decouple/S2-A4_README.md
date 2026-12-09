# drift

Find the configuration your repository forgot to document — before someone clones it and finds out the hard way.

`drift` is a small CLI that compares the configuration your project actually runs with against the `.env.example` (or README) you committed. When the two disagree, it says so. One command, one exit code, no subcommands.

## The problem

You add an environment variable while getting something working. It goes in your shell, maybe in a local `.env` file. The feature ships. The tests pass.

`.env.example` never hears about it.

CI stays green because CI has its own secrets. Your machine stays green because it's your machine. Then someone clones the repo, copies the example file, runs the project, and hits a failure that has nothing to do with their code — with no obvious pointer to what's missing.

That gap isn't a code bug. It's config drift, and it stays invisible until someone else is on the other side of it.

## What it does

Run `drift` in the root of your project. It looks at two things:

- **What you run with** — the environment your project actually sees when it runs on your machine.
- **What you ship** — the `.env.example` you commit, or the setup section of your README if that's where configuration is documented.

Then it reports the difference:

| Finding | Why it matters |
| --- | --- |
| Set locally, missing from the docs | A fresh clone can't reproduce your setup. This is the one that breaks other people. |
| Documented, never set locally | The docs ask for something nobody uses — dead weight, or a path nobody has tested. |

## Install

```sh
go install github.com/woodsettler/drift@latest
```

## Usage

```sh
cd your-project
drift
```

There is nothing to configure and nothing to name. `drift` is a single binary with a single job.

- exit `0` — no drift
- exit `1` — drift found

## What a run looks like

```console
$ drift
2 undocumented keys, 1 stale entry

  STRIPE_WEBHOOK_SECRET
    set in your environment, missing from .env.example

  SENTRY_DSN
    set in your environment, missing from .env.example

  LEGACY_API_HOST
    documented in .env.example, not set in your environment
```

## Use it in CI

The exit code is the interface. Anything that can run a binary can gate on it:

```yaml
- name: Check for config drift
  run: go install github.com/woodsettler/drift@latest && drift
```

## Scope

`drift` is deliberately narrow, and it stays that way:

- **Local only.** It runs on your machine and reads your project. No account, no upload, no service round trip.
- **Reports, doesn't rewrite.** It tells you what's out of sync; it doesn't touch your files.
- **Checks the contract, not the values.** It's looking for a key both sides agree on — not whether the value behind it is correct, reachable, or still secret.

It is not a config loader, a secrets manager, or a linter for your application. Those already exist.

## License

MIT
