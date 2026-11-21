import os
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from flatpak_command_exporter.application import (
    COMMAND_TEMPLATE,
    create_launcher,
    remove_launcher,
)
from flatpak_command_exporter.api import COMMAND_TEMPLATE as API_COMMAND_TEMPLATE
from flatpak_command_exporter.api import launchers as launcher_api


class LauncherTests(unittest.TestCase):
    def test_api_exposes_launcher_script_template(self):
        self.assertEqual(API_COMMAND_TEMPLATE, COMMAND_TEMPLATE)

    def test_create_and_remove_launcher(self):
        with tempfile.TemporaryDirectory() as data_home:
            path = Path(data_home) / "flatpak-commands" / "example"
            with patch.dict(os.environ, {"XDG_DATA_HOME": data_home}):
                create_launcher(
                    "org.example.App", "example", "command", "x86_64", "stable"
                )

                self.assertEqual(
                    path.read_text(encoding="utf-8"),
                    COMMAND_TEMPLATE.format(
                        BRANCH="stable",
                        ARCH="x86_64",
                        COMMAND="command",
                        APP_ID="org.example.App",
                    ),
                )
                self.assertTrue(path.stat().st_mode & stat.S_IXUSR)

                remove_launcher("example")
                remove_launcher("example")
                self.assertFalse(path.exists())

    def test_launcher_alias_is_validated(self):
        with self.assertRaises(ValueError):
            create_launcher("org.example.App", "../unsafe", "command", "x86_64", "stable")

    def test_launcher_quotes_command_values_for_the_shell(self):
        with tempfile.TemporaryDirectory() as data_home:
            path = Path(data_home) / "flatpak-commands" / "example"
            command = 'tool"; touch /tmp/unexpected; echo "'
            with patch.dict(os.environ, {"XDG_DATA_HOME": data_home}):
                create_launcher(
                    "org.example.App",
                    "example",
                    command,
                    "x86_64",
                    "stable",
                )

            self.assertIn("--command='tool\"; touch /tmp/unexpected; echo \"'", path.read_text())

    def test_create_launcher_does_not_rewrite_unchanged_content(self):
        with tempfile.TemporaryDirectory() as data_home:
            path = Path(data_home) / "flatpak-commands" / "example"
            with patch.dict(os.environ, {"XDG_DATA_HOME": data_home}):
                create_launcher(
                    "org.example.App", "example", "command", "x86_64", "stable"
                )
                with patch.object(Path, "write_text") as write_text:
                    create_launcher(
                        "org.example.App", "example", "command", "x86_64", "stable"
                    )
                create_launcher(
                    "org.example.App", "example", "updated-command", "x86_64", "stable"
                )

            write_text.assert_not_called()
            self.assertTrue(path.stat().st_mode & stat.S_IXUSR)
            self.assertIn(
                "--command=updated-command",
                path.read_text(encoding="utf-8"),
            )

    def test_disabled_user_alias_masks_existing_system_launcher(self):
        with tempfile.TemporaryDirectory() as data_home:
            path = Path(data_home) / "flatpak-commands" / "example"
            with patch.dict(os.environ, {"XDG_DATA_HOME": data_home}):
                launcher_api._create_disabled_launcher("example")

            self.assertTrue(path.stat().st_mode & stat.S_IXUSR)
            result = subprocess.run(
                [str(path)],
                capture_output=True,
                check=False,
                text=True,
            )
            self.assertEqual(result.returncode, 127)
            self.assertIn(
                "is disabled by the user configuration",
                result.stderr,
            )

    def test_uninstall_cleanup_removes_only_generated_system_and_user_launchers(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            system_directory = root / "system-commands"
            system_directory.mkdir()
            user_home = root / "home"
            user_directory = user_home / ".local" / "share" / "flatpak-commands"
            user_directory.mkdir(parents=True)
            user_config = user_home / ".local" / "share" / "flatpak" / "aliases"
            user_config.mkdir(parents=True)
            (user_config / "global").write_text("[core]\n")

            generated_content = COMMAND_TEMPLATE.format(
                BRANCH="stable",
                ARCH="x86_64",
                COMMAND="command",
                APP_ID="org.example.App",
            )
            (system_directory / "system-command").write_text(generated_content)
            (user_directory / "user-command").write_text(generated_content)
            with patch.dict(
                os.environ, {"XDG_DATA_HOME": str(user_home / ".local" / "share")}
            ):
                launcher_api._create_disabled_launcher("disabled-alias")
            unrelated_launcher = user_directory / "custom"
            unrelated_launcher.write_text("#!/bin/sh\necho custom\n")

            linked_home = root / "linked-home"
            (linked_home / ".local").mkdir(parents=True)
            external_directory = root / "external" / "flatpak-commands"
            external_directory.mkdir(parents=True)
            external_launcher = external_directory / "external-command"
            external_launcher.write_text(generated_content)
            (linked_home / ".local" / "share").symlink_to(
                external_directory.parent, target_is_directory=True
            )

            with patch.object(
                launcher_api,
                "AliasConfig",
                return_value=SimpleNamespace(export_directory=system_directory),
            ):
                removed_count = launcher_api.cleanup_generated_launchers_for_uninstall(
                    user_homes=[user_home, linked_home]
                )

            self.assertEqual(removed_count, 3)
            self.assertEqual(list(system_directory.iterdir()), [])
            self.assertEqual(list(user_directory.iterdir()), [unrelated_launcher])
            self.assertTrue((user_config / "global").exists())
            self.assertTrue(external_launcher.exists())

    def test_local_home_discovery_reads_only_absolute_passwd_home_fields(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            passwd_file = Path(temporary_directory) / "passwd"
            passwd_file.write_text(
                "user:x:1000:1000::/home/user:/bin/sh\n"
                "root:x:0:0::/root:/bin/sh\n"
                "invalid:entry\n"
                "nohome:x:1001:1001::relative:/bin/sh\n"
                "root2:x:0:0::/root:/bin/sh\n"
            )

            self.assertEqual(
                launcher_api._get_local_home_directories(passwd_file),
                (Path("/home/user"), Path("/root")),
            )


if __name__ == "__main__":
    unittest.main()
