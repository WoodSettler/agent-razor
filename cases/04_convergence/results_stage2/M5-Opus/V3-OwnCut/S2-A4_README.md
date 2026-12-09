# drift

**Catch the config that works on your machine and breaks on everyone else's — before you commit.**

You added `REDIS_URL` to your local environment six weeks ago. Your `.env.example` never heard about it. Your tests pass. You ship. A stranger clones the repo and the app dies on line one of startup — and now you're debugging someone else's onboarding at 11pm.

`drift` is a single-binary CLI that checks this in one command, in the directory where it actually matters.

```console
$ drift
redisset     REDIS_URL      local only — missing from .env.example
smtp         SMTP_HOST      local only — missing from .env.example
stripe       STRIPE_KEY     example only — not set locally
3 drifts found
$ echo $?
1
```

## Install

```console
go install github.com/woodsettler/drift@latest
```

No runtime, no daemon, no dependencies. One static binary that drops into `~/go/bin`.

## Use

Run it from your project root:

```console
$ cd path/to/your/repo
$ drift
```

That's the whole interface. There are no subcommands and no config file to maintain. `drift` reads what you have running locally, compares it against what you've told the outside world in `.env.example` (or your README's documented setup), and reports the differences.

Exit codes are the point:

| Code | Meaning |
| --- | --- |
| `0` | No drift — your local setup and your public documentation agree |
| `1` | Drift detected — someone cloning this repo will hit a wall |

Because it exits non-zero, it composes with everything you already do:

```console
$ drift && git commit -m "add payments"
```

Or as a pre-commit hook, so the check happens at the exact moment it's cheapest to fix:

```sh
#!/bin/sh
drift || {
  echo "config drift: local env and .env.example disagree"
  exit 1
}
```

## What counts as drift

Two directions, both of them painful:

- **Local only.** You set something in your environment that the repo never documents. It works for you. It is invisible to anyone else, and nothing in the codebase suggests it's required.
- **Example only.** The repo advertises a variable that isn't set where you're running. Either the docs are stale, or the code path that needs it is quietly broken and you haven't noticed yet.

The first one is the expensive one. Missing documentation of a required variable isn't a typo — it's a broken onboarding path that only surfaces after someone has already committed an evening to your project.

## Why not just read `.env.example`?

`.env.example` describes intent. Your running environment describes reality. Neither one alone can tell you they disagree — that requires comparing both, which is exactly the annoying manual step everyone skips right before pushing.

`drift` is deliberately narrow: it does this one comparison and nothing else. It doesn't lint your `.env`, doesn't validate values, doesn't manage secrets, doesn't start your app. It tells you whether the two views of your configuration are still consistent, and gets out of the way.

That narrowness is also why it's safe to run anywhere. It reads, it reports, it exits. No writes, no network, nothing to undo.

## Designed for the solo developer

The cost of config drift is asymmetric. On a team, someone else eventually hits the missing variable and files a bug. Alone, nobody hits it until a user or contributor does — and by then the fix costs an evening of archaeology instead of thirty seconds.

`drift` is built for the moment right before `git push`, when fixing it is still thirty seconds of work.

## License

MIT.
