# rware

Application and reusable assurance engine for filesystem operations.

## Architecture

`rware` consumes two independent libraries:

- `fsresource-tree`: filesystem resource discovery and operations.
- `fscryptography`: authenticated file-content encryption and decryption.

Neither dependency is a dependency of the other. This repository owns the application orchestration, assurance engine, diagnostics, and application-level tests.

## Installation

The project currently depends on the development repositories and pinned source revision declared in `pyproject.toml`. Install with:

```sh
python -m pip install .
```

## Command line

```sh
rware --help
```

The application supports selecting a target directory and encrypting or decrypting eligible files. Review the command help and operation log before running it against valuable data.

## Development tests

```sh
python -m pip install -e ".[web]" pytest
python -m pytest -q
```

## License

All rights are reserved. No use, copying, modification, distribution, or sublicensing is permitted without prior explicit authorization from the rights holder.
