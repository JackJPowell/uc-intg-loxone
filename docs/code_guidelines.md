# Code Style

- Code line length: 120
- Use double quotes by default.
- Ruff, ty, and pytest settings live in `pyproject.toml` and follow uc-intg-zwave.
- Tool checks, development, and builds use Python 3.14, the minimum supported version.

## Tooling

Install the default development environment, including test, lint, typing, and build tools:

```shell
uv sync
```

### Verify

Run the code checks on a local developer machine:

```shell
uv run ruff check intg-loxone tests
uv run ty check
uv run pytest
```

Add tests under `tests/`; pytest adds the integration folder to its import path.
Tests cover entity mappings, commands, setup validation, and connection lifecycle.

ty checks the integration source using the configured Python version and import
paths. Annotate new integration code so type checks remain useful.

### Format Code
```shell
uv run ruff format intg-loxone
```

Configure your editor to use Ruff for formatting and import sorting.

### Sort Imports

```shell
uv run ruff check --select I --fix intg-loxone
```
