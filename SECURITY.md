# Security Policy

Because **lazycamp** authenticates with real Basecamp 5 workspaces, it is built with minimal network surface and strict local file permissions.

## Security Guarantees

- **Zero telemetry or third-party relays**: lazycamp talks directly to Basecamp's official endpoints (`https://3.basecampapi.com` and `https://launchpad.37signals.com`) over TLS using statically linked **Mbed TLS 3.6.8 LTS** (with Mozilla CA roots bundled in `/zip/cacert.pem` for Cosmopolitan APE builds and system CA roots on native builds).
- **Local-only credentials (`0600`)**: Saved tokens (`~/.config/lazycamp/credentials.json`) and offline workspace snapshots (`~/.cache/lazycamp/cache-<account>.json`) are written atomically with `0600` (owner read/write only) permissions.
- **No token logging**: Opt-in diagnostic logs (`LAZYCAMP_LOG=/path/to/log`) are created with `0600` permissions and record only request methods, URLs, HTTP status codes, and timing—never `Authorization` headers, cookies, or response bodies.
- **Read-only testing mode**: Run `lazycamp --read-only` (or `LAZYCAMP_READ_ONLY=1`) to browse any workspace with all API writes blocked in the TUI.

## Reporting a Vulnerability

Please **do not** open a public issue for security vulnerabilities, credential leaks, or TLS issues.

Instead, report them privately via [GitHub Security Advisories](https://github.com/shawnyeager/lazycamp/security/advisories/new) or contact the maintainer directly. Include:

- `lazycamp version` and OS/architecture
- Reproduction steps and impact assessment
- Whether the issue affects the native binary, the Cosmopolitan APE, or both
