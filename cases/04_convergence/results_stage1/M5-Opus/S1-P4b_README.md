# drift

**Your machine is not the one that's going to break.**

`drift` is a small CLI that compares the configuration your project actually runs on against the configuration you've documented for everyone else — `.env.example`, the setup section of your README — and fails before you commit if the two disagree.

## Install

```sh
go install github.com/woodsettler/drift@latest
```

This drops the `drift` binary in `$(go env GOPATH)/bin`. If that directory isn't on your `PATH` yet, add it.

## Usage

Run it from your project root:

```sh
drift
```

That's the entire interface — no subcommands, no config file of its own.

| Exit code | Meaning |
| --- | --- |
| `0` | No drift: what you run and what you document agree. |
| `1` | Drift found: at least one config key exists on one side but not the other. |

## The bug it prevents

You added a key to your local environment three weeks ago. It's in your shell profile, in your `.env`, in your muscle memory. It never made it into `.env.example`, and the setup instructions don't mention it.

Everything still works — for you. The app boots, the tests pass, and the diff in review looks completely clean, because nothing in the commit is wrong. Then someone clones the repo, follows your setup instructions exactly, starts it up, and hits an error that only exists on their machine.

They now get to spend twenty minutes working out whether they broke something or you did. That's an expensive question for something so small, and it's a bug you cannot feel from the inside — your environment has been quietly accumulating fixes for months, and your test suite runs against the result.

`drift` settles it before the commit lands, at the moment the fix is still one line long.

## What counts as drift

A config key that your local environment provides but that a fresh clone following your documentation would never get. That's the expensive direction: the code runs here, and the person who pulls it next gets a crash or a confusing `undefined`.

The comparison runs both ways, so it also surfaces the reverse — a key your docs promise that your local setup doesn't actually have — which usually means stale documentation or a `required` value nobody is setting any more.

## Put it where the bug happens

A check that nobody runs is a check that doesn't exist. `drift` exits non-zero, so it slots into whatever already gates your commits.

As a pre-commit hook:

```sh
#!/bin/sh
# .git/hooks/pre-commit

drift || {
  echo "Config drift: update .env.example / README before committing."
  exit 1
}
```

Or in CI, so the check runs even when someone bypasses the hook:

```yaml
- run: echo "$(go env GOPATH)/bin" >> "$GITHUB_PATH"
- run: go install github.com/woodsettler/drift@latest
- run: drift
```

## What it doesn't do

- **It doesn't validate values.** It reports whether a key is accounted for, not whether it's correct. A wrong `DATABASE_URL` that's documented in the right place is not drift — that's a different bug, and it needs a different tool.
- **It isn't a secret scanner.** It compares key names; it has no opinion about what's in your `.env`.
- **It doesn't rewrite your docs.** It tells you what's missing. Deciding how to describe a new setting is your job.
- **It has no idea what your code does.** It knows nothing about your framework, your config loader, or which values are optional. That's the trade-off that keeps it one command with one exit code.

## Why not just…

**…commit your real `.env`?** It has secrets in it, and it will keep having secrets in it.

**…catch it in code review?** There's nothing in the diff to catch. An undocumented requirement reads as working code.

**…let the config library's `required` check handle it?** That check fires on the other person's machine, after they've done everything you asked. `drift` fires on yours, before you push — same information, much smaller bill.

## License

[MIT](LICENSE)
