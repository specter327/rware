# rware

ASP (Assurance and Security Platform) is a file-level assurance and recovery application. The current MVP exposes read-only inventory, recovery-key generation, and authenticated recovery. ASP-X file assurance remains disabled until licensing and platform-classification requirements are complete.

## Components

- **ASP-X (`aspx`)**: generates a recovery key and produces read-only inventories. It does not currently assure or encrypt files.
- **ASP-R (`aspr`)**: discovers and cryptographically verifies recoverable files, then restores them using the recovery key. ASP-R does not require an ASP-X license.
- **ASP-B**: private manufacturing tooling; it is not part of the end-user installation workflow.

ASP uses `fsresource-tree` for filesystem resources and `fscryptography` for authenticated file-content cryptography.

## Installation

The project currently depends on the pinned development repositories declared in `pyproject.toml`.

```sh
python -m pip install .
```

Install the optional dependencies for ASP-R WebGUI with:

```sh
python -m pip install ".[web]"
```

## ASP-X

Generate a new Base64 recovery key. The destination must not already exist:

```sh
aspx --generate-key-file ./recovery.key
```

Create a read-only inventory of an explicitly selected directory:

```sh
aspx --inventory-only --root ./data --output ./inventory.json
```

On supported GNU/Linux hosts, ASP-X also correlates the directory inventory with native platform-dependency evidence. To inspect the host storage assessment separately:

```sh
aspx --platform-inventory --output ./platform-inventory.json
```

Inventory commands do not modify file contents. A non-zero result indicates an incomplete or failed assessment; inspect the report before relying on it.

## ASP-R

Preview authenticated recovery candidates without modifying files:

```sh
aspr --recover-root ./data --key-file ./recovery.key
```

After reviewing the preview, perform recovery:

```sh
aspr --recover-root ./data --key-file ./recovery.key --yes
```

ASP-R does not overwrite an existing destination or follow symbolic links/reparse points. On POSIX systems, it also skips nested mount boundaries. Preserve the recovery key independently of the files being recovered.

To use the local WebGUI:

```sh
aspr --web --port 8765
```

Then open `http://127.0.0.1:8765` in a browser on the same machine. The WebGUI binds only to loopback.

## Development tests

```sh
python -m pip install -e ".[web]" pytest
python -m pytest -q
```

## License

All rights are reserved. No use, copying, modification, distribution, or sublicensing is permitted without prior explicit authorization from the rights holder.
