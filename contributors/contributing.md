# Contributing

All tooling runs in Docker; you only need Docker and [`just`](https://github.com/casey/just).

```bash
just check                         # lint, format, types and tests — the same gate as CI
PYTHON_VERSION=3.15 just check     # on another Python version; the default is 3.12
just fix                           # auto-fix lint and reformat
just test -n0 --pdb                # tests only; arguments go to pytest
just test-wheel                    # end-to-end test on the built wheel, with the newest dependencies
just docker-shell                  # shell inside the app container
```

LocalStack starts on its own. After changing dependencies, run `docker compose build`.

## Pull requests

Branch off `main`, keep each commit to one logical change, run `just check`, and open the PR against
`main`; CI runs the same gate on every supported Python version.

## Extending the library

- [Add a validation rule](how-to-add-a-rule.md)
- [Add a schema parser](how-to-add-a-parser.md)
- [Add a contract store](how-to-add-a-contract-store.md)
