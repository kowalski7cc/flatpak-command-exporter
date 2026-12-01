# Development guide

This file describes project-specific practices for contributors and coding
agents. Keep changes focused, preserve existing behavior unless a change is
intentional, and update this guide when the project conventions change.

## Project shape

- Python package source lives in `src/flatpak_command_exporter/`; automated
  tests live in `tests/`.
- The package provides the shared Flatpak discovery/export behavior, the
  `flatshell` CLI, and the Flatlink GTK/libadwaita GUI. Keep behavior consistent
  across these surfaces and avoid duplicating configuration or export rules.
- `api/` contains the reusable library API, split into data models, ref and
  alias discovery, metadata parsing, launcher operations, and the high-level
  exporter. `application.py` remains a compatibility facade for existing
  imports. `cli_parser.py` owns the shared `argparse` definition, and `cli.py`
  owns command execution and terminal output; `__main__.py` is only the module
  launcher. Export public library types from `__init__.py`.
- CLI and GUI entry points are declared in `pyproject.toml`. Debian package
  contents are controlled by files in `debian/`; RPM contents are controlled
  by `flatpak-command-exporter.spec`. Profile integration lives in `resources/`;
  Flatpak change-monitor code lives in
  `src/flatpak_command_exporter/service/` and systemd units live in `service/`.
- The established application ID and icon prefix is
  `xyz.kowalski7cc`. Preserve it for application identity and installed
  resource names.

## Implementation practices

- Prefer small, readable functions and shared helpers over parallel
  implementations. Keep public behavior explicit and errors visible; do not
  silently turn configuration or filesystem failures into success.
- Preserve type hints where already used. Use standard-library facilities
  unless a dependency is needed for a clear project requirement.
- Configuration and generated launchers support both user and system scopes.
  Resolve user paths with `${XDG_DATA_HOME:-$HOME/.local/share}` and system
  paths from the default system Flatpak installation returned by
  `Flatpak.Installation.new_system()`: aliases are stored in its `aliases/`
  directory and system launchers in the sibling `<installation>-commands`
  directory (normally `/var/lib/flatpak-commands`). System-scope CLI mutations
  require elevated filesystem permissions; Flatlink only changes user
  configuration.
- System-wide command export is disabled by default. User launcher directories
  must precede system launcher directories on `PATH`; a disabled user alias
  masks an enabled system launcher of the same name.
- User alias settings live under `flatpak/aliases/`; system settings live under
  the system Flatpak installation's `aliases/` directory. Both use
  INI/GKeyFile-style files.
  Keep global, app, and alias precedence consistent across the CLI, GUI, and
  export flow. Persist settings before refreshing exports, and report refresh
  failures to the caller.
- In Flatlink, the main-window app switch toggles every discovered command for
  that app by setting per-alias values; it must not change the app-level
  override. The Settings factory reset restores the scope's default policy and
  clears app and alias enable/disable overrides while preserving custom alias
  definitions and the persistent app visibility filter. The independent
  visibility filter defaults to apps with commands and can show all installed
  apps for custom-command creation.
- Validate app IDs and aliases before using them as filenames or launcher
  paths. Be careful when generating shell scripts: preserve argument
  forwarding and safely handle values that could alter shell syntax.
- GUI-only imports should remain lazy so CLI and library use does not require
  GTK at import time. Follow the existing GTK 4/libadwaita patterns and surface
  save/export failures in the interface. Give icon-only controls accessible
  names, preserve keyboard and focus behavior, and add regression coverage for
  new GUI interactions.
- Keep library operations independent of terminal formatting; the CLI should
  format data returned by the library API.
- Keep Debian install manifests, Python entry points, desktop metadata, icons,
  profile scripts, and systemd unit resources in sync when changing commands
  or resources.
- Generate the static Bash completion from `cli_parser.py` with
  `make completion`; keep `shtab` as a build-time dependency only. Debian and
  RPM packages install the generated file under
  `/usr/share/bash-completion/completions/`.
- Keep system and user Flatpak change watchers strictly scoped: the system
  service must refresh system exports only, and the user service must refresh
  that user's exports only. The system service runs as root.
- Keep watcher code, unit files, package manifests, documentation, and
  service regression tests synchronized when changing automatic refresh.
- Manage the Flatlink user-watcher setting through the systemd user manager's
  D-Bus API, using a per-user mask to override global enablement when disabled;
  do not use subprocesses to control systemd.

## Tests and verification

- Add or update tests for behavior changes, especially config precedence,
  persistence, CLI parsing, launcher creation/removal, and user-versus-system
  scope.
- Treat accessibility and behavior-focused test coverage as priorities for GUI
  changes; update README.md and both contributor guides when user workflows or
  development conventions change.
- Prefer isolated tests with temporary directories and mocks for Flatpak,
  filesystem, and GUI dependencies. Do not rely on installed apps or mutate
  the developer's real user configuration.
- Run the full test suite from the repository root:

  ```console
  python -m unittest discover -s tests -v
  ```

- For packaging or install-manifest changes, also build the Debian packages:

  ```console
  make deb
  ```

- Bash completion generation requires `shtab` in the build environment.
  Packaging declares the platform build dependency; local builds can install
  the Python `shtab` package before running `make completion`.

- Validate systemd unit files with `systemd-analyze verify` when changing
  service units. RPM packaging uses systemd RPM macros and presets;
  build it with `make rpm` where `rpmbuild` is available.

- Run `git diff --check` before finishing. Mention any validation that could
  not be run and why.

## Documentation and changes

- Update `README.md` when user-facing commands, installation steps,
  configuration, or current behavior changes.
- Keep examples aligned with the actual CLI help and supported scope. Clearly
  label behavior that is planned but not implemented.
- Do not commit generated packages, build output, personal configuration, or
  secrets. Preserve unrelated worktree changes.
