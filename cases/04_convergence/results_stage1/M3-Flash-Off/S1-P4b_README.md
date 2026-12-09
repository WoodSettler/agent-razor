# drift

**Find the config that works on your machine and breaks on everyone else's — before you push.**

`drift` is a tiny, single-binary CLI for indie developers. Run it in your project root right before committing: it compares the config and environment variables your app actually ran with against the `.env.example` or README you hand out to everyone else, and tells you what's out of sync.

```console
$ drift
drift: 3 differences between your local config and what you ship

  DB_PORT         local only   in your env, missing from .env.example
  REDIS_URL       mismatched   .env.example says "redis://localhost:6379"
                               your env says    "redis://prod-cache:6379"
  STRIPE_KEY      doc only     documented in README, absent from your env

exit status 1
```

No drift, no noise:

```console
$ drift
drift: no drift

exit status 0
```

---

## Why

You set `DB_PORT=5433` months ago because 5432 was taken. It works. You ship. A new contributor clones the repo, copies `.env.example`, runs the app, and gets a connection refused. Nothing was broken — your repo just never told anyone about the one thing that matters.

Linters check your code. `drift` checks the **handoff**: the gap between the environment you verified and the environment you described.

It's built for the "solo dev, works on my laptop" workflow, not for platform teams with a config service.

## Install

```sh
go install github.com/woodsettler/drift@latest
```

Requires Go. Results in one static binary — nothing to install alongside it, no daemon, no config file.

## Usage

```sh
cd your-project
drift
```

- Run it from the project root.
- It takes no subcommands or flags. One command, one answer.
- Exit code `0` means no drift. Exit code `1` means drift was found.

That exit code is the whole integration story — drop it in a pre-commit hook, a `Makefile` target, or CI and it just works as a gate.

```sh
# .git/hooks/pre-commit
#!/bin/sh
drift || {
  echo "Config drift detected — update .env.example / README before committing."
  exit 1
}
```

## License

MIT — see [LICENSE](LICENSE).
