# drift

**Catch "works on my machine" config drift before you commit.**

`drift` is a tiny, single-binary CLI for solo developers. It compares the configuration and environment variables your code actually runs with locally against what your repo tells everyone else — your `.env.example` or README — and flags the gaps before they turn into "cloned it, doesn't run" issues.

## Why

You add a new env var, everything works locally, you push. Someone else pulls, and it breaks, because `.env.example` never got the new key. `drift` catches that mismatch before you commit.

## Install

```sh
go install github.com/woodsettler/drift@latest
```

## Usage

From your project root:

```sh
drift
```

That's it. No subcommands, no config.

| Exit code | Meaning |
|-----------|---------|
| `0` | No drift found |
| `1` | Drift found |

### Run it before every commit

Because it uses plain exit codes, `drift` works as a Git pre-commit hook:

```sh
echo 'drift' > .git/hooks/pre-commit
chmod +x .git/hooks/pre-commit
```

## License

MIT
