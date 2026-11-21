"""Generate and remove shell launchers for Flatpak application commands."""

import logging
import shlex
import stat
import textwrap
from collections.abc import Iterable
from pathlib import Path
from typing import Final

from ..config import AliasConfig
from .metadata import _read_manifest_or_empty, manifest_exported_commands
from .refs import _get_installed_refs, _get_preferred_app_refs


COMMAND_TEMPLATE: Final[str] = textwrap.dedent("""\
    #!/bin/sh
    for arg do shift
        if [ -e "$arg" ]; then
            set -- "$@" "@@" "$(readlink -f "$arg")" "@@"
        else
            set -- "$@" "$arg"
        fi
    done
    exec /usr/bin/flatpak run --branch={BRANCH} --arch={ARCH} --command={COMMAND} --file-forwarding {APP_ID} "$@"
    """)


def _launcher_path(alias: str, *, scope: str = "user") -> Path:
    AliasConfig._validate_alias(alias)
    config = AliasConfig(scope=scope)
    return config.export_directory / alias


def create_launcher(
    app_id: str,
    export: str,
    command: str,
    arch: str,
    branch: str,
    *,
    scope: str = "user",
) -> None:
    path = _launcher_path(export, scope=scope)
    path.parent.mkdir(parents=True, exist_ok=True)
    content = COMMAND_TEMPLATE.format(
        BRANCH=shlex.quote(branch),
        ARCH=shlex.quote(arch),
        COMMAND=shlex.quote(command),
        APP_ID=shlex.quote(app_id),
    )
    logging.debug(
        "Creating launcher for %s alias %s at %s (arch: %s, branch: %s)",
        app_id,
        export,
        path,
        arch,
        branch,
    )
    _write_launcher(path, content)


def _write_launcher(path: Path, content: str) -> None:
    if path.is_file() and path.read_text(encoding="utf-8") == content:
        logging.debug("Launcher at %s is already up to date", path)
    else:
        path.write_text(content, encoding="utf-8")
        logging.info("Wrote launcher at %s", path)
    path.chmod(0o755)


def remove_launcher(export: str, *, scope: str = "user") -> None:
    path = _launcher_path(export, scope=scope)
    try:
        path.unlink()
    except FileNotFoundError:
        logging.debug("No existing launcher for alias %s at %s", export, path)
        pass
    else:
        logging.info("Removed launcher for alias %s at %s", export, path)


def cleanup_generated_launchers_for_uninstall(
    *, user_homes: Iterable[Path] | None = None
) -> int:
    """Remove generated system and standard-path user launchers on full uninstall."""
    system_directory = AliasConfig(scope="system").export_directory
    removed_count = _remove_generated_launchers(system_directory)
    if user_homes is None:
        user_homes = _get_local_home_directories()
    for home in user_homes:
        directory = Path(home) / ".local" / "share" / "flatpak-commands"
        if not _contains_symlink_component(directory, best_effort=True):
            removed_count += _remove_generated_launchers(directory, best_effort=True)
    logging.info(
        "Removed %d generated launcher(s) during package uninstall", removed_count
    )
    return removed_count


def _get_local_home_directories(
    passwd_file: Path = Path("/etc/passwd"),
) -> tuple[Path, ...]:
    try:
        lines = passwd_file.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeError) as error:
        logging.warning(
            "Could not read local account homes from %s: %s", passwd_file, error
        )
        return ()

    homes: set[Path] = set()
    for line in lines:
        fields = line.split(":")
        if len(fields) != 7:
            continue
        home = Path(fields[5])
        if home.is_absolute() and home != Path("/"):
            homes.add(home)
    return tuple(sorted(homes))


def _remove_generated_launchers(
    directory: Path, *, best_effort: bool = False
) -> int:
    if _contains_symlink_component(directory, best_effort=best_effort):
        return 0
    try:
        paths = tuple(directory.iterdir())
    except FileNotFoundError:
        return 0
    except OSError as error:
        if not best_effort:
            raise
        logging.warning("Could not inspect launcher directory %s: %s", directory, error)
        return 0

    removed_count = 0
    for path in paths:
        try:
            if not stat.S_ISREG(path.lstat().st_mode):
                continue
            content = path.read_text(encoding="utf-8")
        except FileNotFoundError:
            continue
        except UnicodeError:
            logging.debug("Ignoring non-text launcher candidate at %s", path)
            continue
        except OSError as error:
            if not best_effort:
                raise
            logging.warning("Could not inspect launcher %s: %s", path, error)
            continue
        if not _is_generated_launcher(content):
            continue
        try:
            path.unlink()
        except FileNotFoundError:
            continue
        except OSError as error:
            if not best_effort:
                raise
            logging.warning("Could not remove user launcher %s: %s", path, error)
            continue
        logging.info("Removed generated launcher at %s", path)
        removed_count += 1
    return removed_count


def _contains_symlink_component(directory: Path, *, best_effort: bool) -> bool:
    for path in (*reversed(directory.parents), directory):
        try:
            mode = path.lstat().st_mode
        except FileNotFoundError:
            return False
        except OSError as error:
            if not best_effort:
                raise
            logging.warning("Could not inspect launcher path %s: %s", path, error)
            return True
        if stat.S_ISLNK(mode):
            logging.warning("Skipping launcher path containing symlink %s", path)
            return True
    return False


def _is_generated_launcher(content: str) -> bool:
    command_prefix = COMMAND_TEMPLATE.split("{BRANCH}", 1)[0]
    command_suffix = ' "$@"\n'
    if content.startswith(command_prefix) and content.endswith(command_suffix):
        command = (
            "exec /usr/bin/flatpak run --branch="
            + content[len(command_prefix) : -len(command_suffix)]
            + ' "$@"'
        )
        try:
            arguments = shlex.split(command)
        except ValueError:
            return False
        return (
            len(arguments) == 9
            and arguments[:3] == ["exec", "/usr/bin/flatpak", "run"]
            and arguments[3].startswith("--branch=")
            and arguments[4].startswith("--arch=")
            and arguments[5].startswith("--command=")
            and arguments[6] == "--file-forwarding"
            and bool(arguments[7])
            and arguments[8] == "$@"
        )

    mask_prefix = "#!/bin/sh\nprintf '%s\\n' "
    mask_suffix = " >&2\nexit 127\n"
    if not content.startswith(mask_prefix) or not content.endswith(mask_suffix):
        return False
    message = content[len(mask_prefix) : -len(mask_suffix)]
    try:
        arguments = shlex.split("printf '%s\\n' " + message + " >&2")
    except ValueError:
        return False
    return (
        len(arguments) == 4
        and arguments[:2] == ["printf", r"%s\n"]
        and arguments[3] == ">&2"
        and arguments[2].startswith("Flatpak command ")
        and arguments[2].endswith(" is disabled by the user configuration.")
    )


def _create_disabled_launcher(alias: str) -> None:
    path = _launcher_path(alias)
    path.parent.mkdir(parents=True, exist_ok=True)
    message = shlex.quote(
        f"Flatpak command {alias!r} is disabled by the user configuration."
    )
    _write_launcher(path, f"#!/bin/sh\nprintf '%s\\n' {message} >&2\nexit 127\n")
    logging.info("Created user mask for disabled system alias %s at %s", alias, path)


def _launcher_is_for_app(path: Path, app_id: str) -> bool:
    expected_suffix = f" --file-forwarding {shlex.quote(app_id)} \"$@\""
    try:
        content = path.read_text(encoding="utf-8")
    except UnicodeError:
        logging.warning("Ignoring non-text launcher at %s", path)
        return False
    return content.startswith("#!/bin/sh\n") and any(
        line.startswith("exec /usr/bin/flatpak run --branch=")
        and line.endswith(expected_suffix)
        for line in content.splitlines()
    )


def _get_app_launcher_aliases(directory: Path, app_id: str) -> set[str]:
    try:
        paths = list(directory.iterdir())
    except FileNotFoundError:
        return set()

    return {
        path.name
        for path in paths
        if path.is_file()
        and not path.is_symlink()
        and _launcher_is_for_app(path, app_id)
    }


def export_commands(
    config: AliasConfig | None = None,
    *,
    app_id: str | None = None,
    include_system: bool = True,
    scope: str | None = None,
    system: bool = False,
) -> None:
    """Export commands, reconciling stale launchers for an optional app ID."""
    if config is None:
        config = AliasConfig(
            scope="system" if system or scope == "system" else "user"
        )

    scope_name = getattr(config, "scope", "user")
    if scope is not None:
        scope_name = scope
    if system:
        scope_name = "system"
    if app_id is not None:
        config.app_path(app_id)
    logging.info("Exporting Flatpak commands for %s scope", scope_name)

    installed_refs = _get_installed_refs(
        scope=scope_name,
        include_system=include_system,
    )
    refs_by_app_id = _get_preferred_app_refs(installed_refs, scope_name)

    launchers: dict[str, tuple[str, str, str, str]] = {}
    disabled_aliases: set[str] = set()
    app_disabled_aliases: set[str] = set()
    app_aliases: set[str] = set()
    logging.info(
        "Preparing launchers for %d installed applications",
        len(refs_by_app_id),
    )

    for current_app_id, preferred_refs in refs_by_app_id.items():
        for installed_ref in preferred_refs:
            ref = installed_ref.ref
            manifest = _read_manifest_or_empty(
                installed_ref.installation_path,
                ref.get_name(),
                ref.get_arch(),
                ref.get_branch(),
            )
            custom_aliases = config.custom_aliases(current_app_id)
            if manifest is None and not custom_aliases:
                continue

            exported_commands = manifest_exported_commands(
                ref.get_name(), manifest or {}
            )
            exported_commands = {**exported_commands, **custom_aliases}
            for export, command in exported_commands.items():
                if current_app_id == app_id:
                    app_aliases.add(export)
                if not config.is_alias_enabled(current_app_id, export):
                    logging.debug(
                        "Skipping disabled alias %s for %s", export, current_app_id
                    )
                    disabled_aliases.add(export)
                    if current_app_id == app_id:
                        app_disabled_aliases.add(export)
                    continue
                launcher = (
                    current_app_id,
                    command,
                    ref.get_arch(),
                    ref.get_branch(),
                )
                logging.debug(
                    "Scheduling launcher for alias %s from %s", export, current_app_id
                )
                launchers.setdefault(export, launcher)
    removed_count = 0
    app_export_directory = (
        config.export_directory
        if getattr(config, "scope", "user") == scope_name
        else AliasConfig(scope=scope_name).export_directory
    )
    previous_app_aliases = (
        set()
        if app_id is None
        else _get_app_launcher_aliases(app_export_directory, app_id)
    )
    if app_id is None:
        aliases_to_remove = disabled_aliases - launchers.keys()
        aliases_to_mask = aliases_to_remove
        launchers_to_create = launchers
    else:
        affected_aliases = previous_app_aliases | app_aliases
        aliases_to_remove = (
            previous_app_aliases | app_disabled_aliases
        ) - launchers.keys()
        aliases_to_mask = app_disabled_aliases - launchers.keys()
        launchers_to_create = {
            alias: launchers[alias]
            for alias in affected_aliases
            if alias in launchers
            and (
                alias in previous_app_aliases
                or launchers[alias][0] == app_id
            )
        }
    system_export_directory = (
        AliasConfig(scope="system").export_directory
        if scope_name == "user" and aliases_to_remove
        else None
    )
    for export in aliases_to_remove:
        AliasConfig._validate_alias(export)
        if (
            scope_name == "user"
            and export in aliases_to_mask
            and system_export_directory is not None
            and (system_export_directory / export).is_file()
        ):
            _create_disabled_launcher(export)
        elif scope_name == "user":
            remove_launcher(export)
        else:
            remove_launcher(export, scope=scope_name)
        removed_count += 1
    for export, (launcher_app_id, command, arch, branch) in launchers_to_create.items():
        if scope_name == "user":
            create_launcher(launcher_app_id, export, command, arch, branch)
        else:
            create_launcher(
                launcher_app_id, export, command, arch, branch, scope=scope_name
            )
    logging.info(
        "Exported %d launchers and processed %d disabled aliases for %s scope",
        len(launchers_to_create),
        removed_count,
        scope_name,
    )
