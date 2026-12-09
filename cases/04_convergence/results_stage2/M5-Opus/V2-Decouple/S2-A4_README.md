# drift

Catch the configuration that works on your machine and breaks on everyone else's.

`drift` is a single-binary CLI for people who ship small projects alone. Before you commit, it compares the configuration and environment variables your project actually runs with against the `.env.example` or README you publish for everyone else — and tells you when the two have quietly come apart.

## The problem

You export a key in your shell, rename it in code, add a "just for now" default, and the app runs. Six weeks later someone clones the repo, copies `.env.example` as instructed, and gets a stack trace on the first line of setup — because the thing they were told to set is not the thing the code reads.

Nothing catches this. Your tests pass, because your machine still has the old variable. The gap lives between your environment and your documentation, and only a comparison of the two can find it.

## Install

```sh
go install github.com/woodsettler/drift@latest
```

## Use

From your project root:

```sh
drift
```

That is the entire interface — no subcommands, no arguments.

## Exit codes

| Code | Meaning |
|------|---------|
| `0` | Your local configuration and your published documentation agree |
| `1` | They don't — drift found |

## Scope

`drift` does exactly one thing: it compares what runs locally against what the repo promises. Everything else is out of scope on purpose.

- It doesn't run your app, your tests, or your build.
- It's not a secret manager, and it isn't a `.env` generator for new clones.
- It doesn't decide which side is right — that's still your call at review time.

## Why not just `diff .env .env.example`?

A diff compares two files. Drift is what happens when those two files are both wrong in the same way: the variable exists in your `.env`, your code stopped reading it in March, and the example file keeps documenting it faithfully forever. Files agreeing tells you nothing about whether the program agrees with them.

## License

MIT
