# Contributing

All tooling runs in Docker; you only need Docker and [`just`](https://github.com/casey/just).

## Setup

```bash
cp .env.local .env   # one-time; .env.local holds fake LocalStack credentials, .env is gitignored
just docker-up       # start the app container and LocalStack
just check           # lint, format check, typecheck and tests — the same gate as CI
```

| Command | What it does |
|---|---|
| `just check` | Full quality gate |
| `just fix` | Auto-fix lint and reformat |
| `just test` / `just test-seq` | Tests in parallel / sequentially (for `--pdb`) |
| `just docker-shell` | Shell inside the app container |

The rest are in the `justfile`.

## Pull requests

Branch off `main`, keep each commit to one logical change, run `just check`, and open the PR against
`main`; CI runs the same gate.

## Extending the library

- [Add a validation rule](how-to-add-a-rule.md)
- [Add a schema parser](how-to-add-a-parser.md)
- [Add a contract store](how-to-add-a-contract-store.md)
