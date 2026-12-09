# drift

Catch the config that only exists on your machine — before you commit.

`Go` · `MIT` · one binary, no config

---

Your code compiles, the tests pass, the app runs. Then someone clones the repo, starts it up, and gets:

```
Error: STRIPE_WEBHOOK_SECRET is not set
```

The bug was never in the code. It's a variable you added to your `.env` last Tuesday and never mentioned in `.env.example`.

That's config drift: the machine you built on knows something the repo forgot to tell anyone else. It's invisible locally, and it's the first thing a new contributor hits.

`drift` makes it visible in one command.

## Install

```sh
go install github.com/woodsettler/drift@latest
```

Needs a Go toolchain to install. The binary itself is static and has no runtime dependencies.

## Usage

Run it at the project root:

```sh
cd path/to/your-project
drift
```

It compares the config your local run actually uses against the config your repo documents for everyone else — `.env.example`, README, docs. No config file, no daemon, nothing to wire up.

| exit code | meaning |
| :-- | :-- |
| `0` | no drift — what you run with and what you document agree |
| `1` | drift found — one side has keys the other doesn't |

That's the whole interface. Exit `1` means: someone who clones this repo will hit a missing key.

### Example

```console
$ drift
✗ 2 keys you run with are missing from .env.example
    STRIPE_WEBHOOK_SECRET
    SENTRY_DSN
✗ 1 key documented in .env.example is not set locally
    LEGACY_API_HOST

update .env.example before you push
```

## Run it before every commit

```sh
cat > .git/hooks/pre-commit <<'EOF'
#!/bin/sh
drift || { echo "→ config drift, update .env.example"; exit 1; }
EOF
chmod +x .git/hooks/pre-commit
```

## What it does, and what it won't

- **Compares key names, not values.** Your secrets stay in your `.env`; `drift` never prints or sends them.
- **Local only.** It reads files in your repo and the config your own run uses. No network calls.
- **It can't tell you your values are correct.** A wrong API key is still your problem. `drift` only answers whether the next person knows the key exists at all.
- **Not a schema validator, not a secret scanner, not a dotenv loader.** One question, one answer.

## License

MIT
