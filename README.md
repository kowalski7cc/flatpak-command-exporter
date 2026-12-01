# Flatpak Command Exporter

**Make command-line tools shipped inside your Flatpaks available from your
terminal.**

Flatpak Command Exporter discovers commands declared by installed Flatpak
applications and creates small launchers in your user data directory. Use
**`flatshell`** to inspect and configure exports, or **Flatlink** to manage
aliases in a graphical interface.

> **Scope:** The exporter supports both user and system scopes. User
> configuration and launchers live under `${XDG_DATA_HOME:-$HOME/.local/share}`
> and system alias configuration lives in the default system Flatpak
> installation's `aliases/` directory (normally `/var/lib/flatpak/aliases/`).
> System launchers are written beside that installation (normally
> `/var/lib/flatpak-commands/`) and require elevated filesystem permissions.
> Flatlink only changes user configuration, including when managing system-app
> refs. System-scope `flatshell` changes operate directly and require elevated
> filesystem permissions; use `--user` for per-user changes.

## What you can do

- Export commands declared in an app's Flatpak manifest, including
  `x-export-commands` and `export-commands`.
- Supplement manifest commands with curated defaults for additional tools
  shipped by some apps; commands explicitly declared by a manifest take
  precedence when names conflict.
- Choose whether aliases are exported by default, then override that choice for
  individual apps or aliases.
- Keep system-wide command export disabled by default; user overrides take
  precedence over system launchers.
- Add your own aliases for commands inside user- or system-installed Flatpaks.
- Search and toggle apps and aliases in Flatlink.
- Refresh user command exports from Flatlink after installing an app.
- Automatically refresh exports when Flatpak apps are installed, updated, or removed.
- Keep generated launchers on your `PATH` using the included profile script.

## Quick start

After installing a package, open a new login session so the profile script can
add user and system launcher directories to `PATH`. Then list available aliases
and export them:

```console
flatshell list --all
flatshell export --user
```

Run an exported command by its alias, just as you would run any other command:

```console
gimp
```

Use `flatlink` to browse and toggle aliases with the GUI. Settings changed in
either the GUI or the CLI are saved and the corresponding export scope is
refreshed. The Debian, RPM, and Arch packages also install Bash completion for
`flatshell`; it is loaded automatically when `bash-completion` is enabled.

## Install

### Debian package

The project builds five Debian packages: `flatpak-command-exporter-core` for
the Python API, `flatpak-command-exporter-cli` for `flatshell`,
`flatpak-command-exporter-gui` for Flatlink,
`flatpak-command-exporter-service` for automatic refresh and shell
integration, and `flatpak-command-exporter` as a metapackage that installs the
CLI, GUI, and service. The CLI, GUI, and service each depend on core; the
service does not require either interface package. To build all packages from
a source checkout, install the build dependencies listed in `debian/control`,
then run:

```console
make deb
```

The resulting `.deb` files are written to the parent directory. Install
`flatpak-command-exporter` for the default complete setup, or install individual
packages as needed. The service package installs `flatpak-exported-commands.sh`
into `/etc/profile.d/`; start a new login session after installation for the
`PATH` change to take effect. Non-Debian installations can run
`flatshell install-profile --user` to set up shell integration for the current
user, or
`sudo flatshell install-profile --system` to install it in `/etc/profile.d/`.
The user installation updates
`~/.profile` and applies to login shells that read that file.

On complete removal of the service package, Debian and RPM uninstall hooks
remove generated system launchers and best-effort remove generated user
launchers from local accounts' standard `~/.local/share/flatpak-commands/`
directories. Alias configuration is preserved. Custom `XDG_DATA_HOME` paths
and non-local home directories cannot be discovered by package hooks and are
left untouched; upgrades do not remove launchers.

### Fedora RPM

On Fedora 44 or 45, install the RPM build and project dependencies, then build
directly from the source checkout:

```console
sudo dnf install flatpak-devel gtk4 libadwaita make \
  pyproject-rpm-macros python3-devel python3-gobject python3-shtab \
  systemd-rpm-macros \
  python3-pip python3-setuptools rpm-build
make rpm
```

The spec derives its version from `pyproject.toml` and builds core, CLI, GUI,
service, and metapackage RPMs. CLI, GUI, and service depend on core; the
service does not require the CLI or GUI. `rpmbuild` writes the packages under
`~/rpmbuild/RPMS/noarch/` by default.

### Arch Linux

On Arch Linux, install the packaging tools and build dependencies, then build
the core, CLI, GUI, service, and metapackage packages from a source checkout:

```console
sudo pacman -S --needed base-devel gettext git python python-shtab
make apk
```

The resulting `.pkg.tar.zst` packages are written to the repository root.
Install `flatpak-command-exporter` for the default complete setup, or install
individual packages with `pacman -U`. The metapackage installs the CLI, GUI,
and service. The service package installs and enables the system and user
change-monitor services.
Check their status with:

```console
sudo systemctl status flatpak-command-exporter-system.service
systemctl --user status flatpak-command-exporter-user.service
```

### Development containers

The `.devcontainer/` directory includes configurations for Fedora 45 RPM in
`.devcontainer/fedora/`, Arch Linux PKGBUILD/makepkg in `.devcontainer/arch/`,
and Debian 13 (trixie) package development in `.devcontainer/debian-trixie/`.
In VS Code, reopen the repository in a container and choose the desired
configuration. The Debian container supports `make deb`; the Arch container
includes `base-devel`, `namcap`, and `python-shtab` for `make apk`.

### Requirements

- Flatpak and Python 3.13 or newer for the core API and command-line tools.
- PyGObject and the Flatpak GObject introspection bindings for core.
- systemd and Gio file monitoring for event-driven export refresh.
- System-scope CLI operations require elevated filesystem permissions. Debian,
  Fedora, and Arch packages install separate system and user watcher services.
- GTK 4, libadwaita, and their introspection data to run Flatlink; these are
  only needed by the GUI package.

### Automatic export refresh

The watcher implementation lives in
`src/flatpak_command_exporter/service/`. The Debian, RPM, and Arch service
packages install system and per-user watcher services
that refresh exports after Flatpak apps are installed, updated, or removed.
They monitor deployment directories and debounce related file events before
refreshing. The system service runs as root and writes only system launchers.
Each user's service refreshes that user's launchers, monitoring that user's
Flatpak installation and the system installation so user overrides stay
current for system-installed apps. App-scoped refreshes clean up stale aliases
and preserve aliases still provided by other installed apps.

The package presets enable both services by default. To inspect or disable
either service:

```console
sudo systemctl status flatpak-command-exporter-system.service
systemctl --user status flatpak-command-exporter-user.service
sudo systemctl disable --now flatpak-command-exporter-system.service
systemctl --user disable --now flatpak-command-exporter-user.service
```

Flatlink's Settings page provides an **Enable automatic export refresh**
switch when the systemd user manager recognizes the user service unit. Changing
the switch applies immediately through systemd's D-Bus API. Turning it off
masks the unit for the current user as well as stopping it, so a unit enabled
globally will not restart automatically for that user. Turning it back on
removes the per-user mask, enables the unit, and starts it.

## CLI

The supported commands are `flatshell` for the CLI and `flatlink` for the GUI.

### Inspect and export

```console
# List refs for an app across user and system installations
flatshell list org.gimp.GIMP

# List aliases for all discovered user and system refs
flatshell list --all

# Limit listing to refs in one installation
flatshell list --all --user
flatshell list --all --system

# Include the Flatpak command behind each alias
flatshell list --all --complete

# Generate or refresh enabled user launchers for user and system refs
flatshell export --user

# Refresh enabled launchers for one app only
flatshell export org.gimp.GIMP --user

# Generate or refresh system launchers (system scope is the default)
sudo flatshell export
```

An app-scoped export reconciles that app's launchers, removes stale aliases,
and restores aliases still provided by another app without disturbing
unrelated launchers. Omit the app ID to refresh the selected scope as a whole.

### Configure defaults and apps

New user configurations enable aliases by default; new system configurations
disable them by default. System scope is the CLI default and requires root;
add `--user` for per-user settings:

```console
sudo flatshell config default-export all
flatshell config default-export none --user
```

Enable or disable every alias for one app, or override a single alias:

```console
# User app-level setting
flatshell enable org.gimp.GIMP --user
flatshell disable org.gimp.GIMP --user

# User alias-level setting
flatshell enable org.gimp.GIMP gimp --user
flatshell disable org.gimp.GIMP gimp --user
```

System settings are the default; pass `--user` to change the current user's
settings. System changes write configuration and launchers directly, so run
`flatshell` with the required elevated permissions.

### Add a custom alias

Custom aliases map a new command name to a command available inside an
installed Flatpak. System scope is the default; use `--user` for user settings.
System changes require elevated permissions:

```console
flatshell add org.gimp.GIMP my-gimp gimp --user
sudo flatshell add org.example.App my-command command
```

Remove a custom alias and disable that alias:

```console
flatshell remove org.gimp.GIMP my-gimp --user
sudo flatshell remove org.example.App my-command
```

### Logging

`flatshell` shows warnings and errors by default. Set `LOGLEVEL` to include
operational details or troubleshooting output:

```console
LOGLEVEL=INFO flatshell list --all
LOGLEVEL=DEBUG flatshell export --user
```

Supported levels are `DEBUG`, `INFO`, `WARNING`, `ERROR`, and `CRITICAL`.
Debug logs include discovery and launcher decisions; command output remains
unchanged.

## Flatlink

Launch the GUI from the terminal with:

```console
flatlink
```

![Flatlink window showing exported Flatpak commands](screenshots/flatlink.png)

The window lists one expandable row per app ID, showing the current ref's
commands. The All filter prefers a user installation when available; the
User/System filters show the current ref from that installation. Each app has
a switch for its commands; individual alias settings take precedence over the
app and global defaults. Expand an app to see each alias, its command,
and its enable/disable switch. In the header bar, use the search button to
reveal a search field above the app list, then the filter menu to
choose All, User, or System apps. A separate filter shows apps with commands
by default, including disabled and custom commands; select **All installed
apps** to also show apps without commands. This choice is remembered across
restarts. An app without commands in the selected installation has no expand
arrow and its switch is disabled. The hamburger menu follows the filter. Alias
switches store per-command user overrides.
The app switch enables or disables all commands in that app together without
changing its app-level override. These settings also apply to system-installed
apps and refresh user launchers without requesting system authorization.
Use the plus button on an app row to add a custom command: enter the Flatpak
command and the external alias to export it under. Custom aliases have a
delete button beside their switch; removal requires confirmation.

The hamburger menu's **Settings** page controls the global default and lists
enabled and disabled app overrides. Use the plus button to choose an installed
app from a list showing one entry per app with its name and ID. Use the arrow
keys to navigate the list and Enter to apply the selected app; Tab moves from
Cancel into the list. Clicking an entry applies it too. The override applies
to every ref of that app.
The remove button clears the app override and returns to the global default.
Use **Reset to factory defaults** to restore the default export policy and
clear app and command-level enable/disable overrides. Custom alias definitions
and the app visibility filter are preserved.
The refresh button exports all user commands, like `flatshell export --user`.
Settings also includes the About window with version and author information
from the project metadata.

## Configuration and files

User configuration is stored below:

```text
${XDG_DATA_HOME:-$HOME/.local/share}/flatpak/aliases/
├── global
└── <app_id>
```

System configuration is stored under the default system Flatpak installation,
resolved through the Flatpak API (normally):

```text
/var/lib/flatpak/aliases/
├── global
└── <app_id>
```

The files use an INI/GKeyFile-style format. For example:

```ini
# global
[core]
default-export = none
```

```ini
# <app_id>
[app]
enabled = true

[aliases]
gimp = true
gimp-console = false

[custom-aliases]
my-gimp = gimp
```

Settings are resolved from most specific to least specific:

1. An alias setting in the app file.
2. The app-level `enabled` setting.
3. The global `default-export` policy.

`all` enables aliases by default; `none` disables them by default. New system
configurations default to `none`, while new user configurations default to
`all`. An explicit app or alias setting takes precedence over the
less-specific setting.

Generated launcher scripts are stored in:

```text
${XDG_DATA_HOME:-$HOME/.local/share}/flatpak-commands/
/var/lib/flatpak-commands/
```

The profile script resolves the system installation dynamically and adds both
launcher directories to `PATH`, with the user directory first. If a user
override disables a command that has a system launcher, a user-side mask
prevents the system command from taking effect.
Debian installs it in `/etc/profile.d/`; `flatshell install-profile --user`
installs a user copy and sources it from `~/.profile`.

## How it works

1. The exporter enumerates installed Flatpak app refs and reads their
   `files/manifest.json` command declarations. A built-in command map supplies
   aliases for known apps whose manifests do not declare them.
   The map includes GNOME and KDE Flathub apps with conventional host commands.
2. The API and list commands retain each distinct branch and architecture,
   preferring the user installation when the same ref exists in both scopes.
   Export tries the current ref first and falls back to the last enumerated ref
   when resolving launcher name collisions.
3. For each selected ref, it combines declared commands with custom aliases
   and applies the selected configuration. User exports include system refs;
   system exports are disabled by default.
4. For enabled aliases, it writes an executable launcher that invokes
   `flatpak run` with the app ID, branch, architecture, and command. User
   launchers take precedence over system launchers; disabled user aliases mask
   system launchers with the same name.
5. The profile script exposes the directories on `PATH`, so commands can be
   started directly from a terminal.

Flatlink and `flatshell` use the same configuration and export implementation,
so changing a setting in either interface produces the same result.

## Python library

The package can also be used from Python. `FlatpakCommandExporter` provides
methods to inspect aliases and command groups, refresh generated launchers, and
update export settings:

```python
from flatpak_command_exporter import FlatpakCommandExporter

exporter = FlatpakCommandExporter()
aliases = exporter.get_exported_aliases()
groups = exporter.get_command_groups(include_system=True)
exporter.export_commands("org.gimp.GIMP")
exporter.set_alias_enabled("org.gimp.GIMP", "gimp", True)
```

The public types are available from `flatpak_command_exporter` or
`flatpak_command_exporter.api`. Existing imports from
`flatpak_command_exporter.application` remain supported.

The `set_*` and `add_custom_alias` methods save settings and refresh generated
launchers. `remove_custom_alias` removes the custom alias, disables it, and
refreshes exports. A custom `AliasConfig` can be passed to the constructor to
control the configuration location. The library requires Flatpak and
PyGObject with Flatpak introspection bindings; GTK is only needed for Flatlink.
See [DEVELOPERS.md](DEVELOPERS.md#python-api) for discovery filters, scope
selection, result models, lower-level helpers, and additional examples.

## Development

Run the test suite from a source checkout:

```console
python -m unittest discover -s tests -v
```

Build the Debian packages with `make deb`. The test suite covers configuration
precedence and persistence, CLI compatibility, launcher generation, library
operations, and Flatpak alias discovery.

Update the Debian, RPM spec, and AppStream release changelogs together with
`make release`. The individual `make changelog`, `make spec`, and
`make metainfo` targets can also be run separately. Set `SOURCE_DATE_EPOCH` to
choose a reproducible date for new entries.

## Recent changes

- Added per-user global and per-app alias configuration in
  `flatpak/aliases/`.
- Added app and alias enable/disable settings, default export policies, and
  custom aliases.
- Added the `flatshell` CLI configuration commands and Flatlink controls,
  including app-level defaults, user-only app and alias overrides, a Settings
  page, export refresh, and About window.
- Updated Debian packaging to install the renamed profile script
  automatically.
- Replaced Flatpak path watchers with boot-plus-daily system and user refresh
  timers.
- Kept the existing application ID prefix, `xyz.kowalski7cc`, and standardized
  the GUI command name as lowercase `flatlink`.

## License

Flatpak Command Exporter is distributed under the MIT License. See
[LICENSE](LICENSE) for the full text.
