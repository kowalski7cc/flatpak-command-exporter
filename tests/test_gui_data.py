import os
import runpy
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, call, patch

from flatpak_command_exporter import FlatpakCommandExporter
from flatpak_command_exporter.api import discovery as core
from flatpak_command_exporter.api import exporter as api_exporter
from flatpak_command_exporter.api.refs import _InstalledRef
from flatpak_command_exporter.gui import (
    find_desktop_file,
    get_exported_icon,
    get_project_details,
    main,
)
from flatpak_command_exporter.gui.accessibility import (
    set_accessible_label,
    set_decorative,
)
from flatpak_command_exporter.gui.data import (
    get_aliases_by_scope,
    get_apps_by_scope,
    get_app_ref_choices,
)
from flatpak_command_exporter.gui import data as gui_data
from flatpak_command_exporter.gui.preferences import (
    load_show_all_apps,
    save_show_all_apps,
)
from flatpak_command_exporter.gui.menu import create_main_menu
from flatpak_command_exporter.gui.settings import (
    _configure_responsive_label,
    _handle_app_selection,
    _make_icon_button,
    _make_app_override_row,
    _reset_factory_preferences,
    _update_app_selection,
)
from flatpak_command_exporter.gui.application import (
    _app_commands_enabled,
    _connect_app_filter_choices,
    _update_app_list,
    _configure_ellipsized_label,
    _confirm_custom_alias_removal,
    _group_app_aliases,
    _make_custom_alias_add_button,
    _make_custom_alias_remove_button,
    _make_empty_app_container,
    _make_header_controls,
    _make_list_content,
    _make_list_scroller,
    _make_scope_filter_controls,
    _make_search_controls,
    _show_add_custom_alias_dialog,
    _set_app_commands_enabled,
)


class AliasDataTests(unittest.TestCase):
    def test_search_control_reveals_animated_entry_and_preserves_query(self):
        entry = Mock()
        button = Mock()
        revealer = Mock()
        revealed = [False]
        revealer.get_reveal_child.side_effect = lambda: revealed[0]
        revealer.set_reveal_child.side_effect = (
            lambda value: revealed.__setitem__(0, value)
        )
        slide_down = object()
        accessible_label = object()
        gtk = SimpleNamespace(
            SearchEntry=Mock(return_value=entry),
            Button=SimpleNamespace(
                new_from_icon_name=Mock(return_value=button)
            ),
            Revealer=Mock(return_value=revealer),
            RevealerTransitionType=SimpleNamespace(
                SLIDE_DOWN=slide_down
            ),
            AccessibleProperty=SimpleNamespace(LABEL=accessible_label),
            StateFlags=SimpleNamespace(CHECKED=object()),
        )
        checked_state = gtk.StateFlags.CHECKED

        entry, button, revealer = _make_search_controls(
            gtk, "keep this query", False
        )

        gtk.Button.new_from_icon_name.assert_called_once_with(
            "system-search-symbolic"
        )
        button.set_tooltip_text.assert_called_once_with(
            "Search apps and commands"
        )
        button.update_property.assert_called_once_with(
            [accessible_label], ["Search apps and commands"]
        )
        entry.update_property.assert_called_once_with(
            [accessible_label], ["Search apps and commands"]
        )
        self.assertFalse(revealer.get_reveal_child())
        button.set_state_flags.assert_not_called()
        button.unset_state_flags.assert_not_called()
        revealer.set_child.assert_called_once_with(entry)
        revealer.set_transition_type.assert_called_once_with(
            slide_down
        )
        revealer.set_transition_duration.assert_called_once_with(180)
        entry.set_text.assert_called_once_with("keep this query")

        toggle_search = button.connect.call_args.args[1]
        toggle_search(button)
        self.assertTrue(revealer.get_reveal_child())
        button.set_state_flags.assert_called_once_with(checked_state, True)
        entry.grab_focus.assert_called_once_with()
        toggle_search(button)
        self.assertFalse(revealer.get_reveal_child())
        button.unset_state_flags.assert_called_once_with(checked_state)
        button.grab_focus.assert_called_once_with()
        entry.set_text.assert_called_once_with("keep this query")

    def test_open_search_starts_with_pressed_search_button(self):
        button = Mock()
        gtk = SimpleNamespace(
            SearchEntry=Mock(return_value=Mock()),
            Button=SimpleNamespace(
                new_from_icon_name=Mock(return_value=button)
            ),
            Revealer=Mock(return_value=Mock()),
            RevealerTransitionType=SimpleNamespace(SLIDE_DOWN=object()),
            AccessibleProperty=SimpleNamespace(LABEL=object()),
            StateFlags=SimpleNamespace(CHECKED=object()),
        )

        _make_search_controls(gtk, "", True)

        button.set_state_flags.assert_called_once_with(
            gtk.StateFlags.CHECKED, True
        )
        button.unset_state_flags.assert_not_called()

    def test_scope_filter_uses_accessible_grouped_radio_choices(self):
        button = Mock()
        choices = []
        choice_labels = ["All apps", "User apps", "System apps"]

        def make_choice(label):
            choice = Mock()
            choice.label = label
            choice.active = False
            choice.set_active.side_effect = (
                lambda active: setattr(choice, "active", active)
            )
            choices.append(choice)
            return choice

        box = Mock()
        popover = Mock()
        accessible_label = object()
        gtk = SimpleNamespace(
            MenuButton=Mock(return_value=button),
            Box=Mock(return_value=box),
            CheckButton=Mock(side_effect=make_choice),
            Separator=Mock(return_value=Mock()),
            Popover=Mock(return_value=popover),
            Orientation=SimpleNamespace(VERTICAL=object(), HORIZONTAL=object()),
            AccessibleProperty=SimpleNamespace(LABEL=accessible_label),
        )

        button, choices, app_choices = _make_scope_filter_controls(gtk, 1, False)

        button.set_icon_name.assert_called_once_with("view-reveal-symbolic")
        button.set_size_request.assert_called_once_with(40, 40)
        button.set_tooltip_text.assert_called_once_with(
            "Filter apps"
        )
        button.update_property.assert_called_once_with(
            [accessible_label], ["Filter apps"]
        )
        self.assertEqual(
            [choice.label for choice in choices],
            choice_labels,
        )
        self.assertEqual(
            [choice.active for choice in choices], [False, True, False]
        )
        for choice in choices[1:]:
            choice.set_group.assert_called_once_with(choices[0])
        self.assertEqual(
            [choice.label for choice in app_choices],
            ["Apps with commands", "All installed apps"],
        )
        self.assertEqual([choice.active for choice in app_choices], [True, False])
        app_choices[1].set_group.assert_called_once_with(app_choices[0])
        box.append.assert_has_calls([
            *(call(choice) for choice in choices),
            call(gtk.Separator.return_value),
            *(call(choice) for choice in app_choices),
        ])
        popover.set_child.assert_called_once_with(box)
        button.set_popover.assert_called_once_with(popover)

    def test_app_filter_combines_scope_commands_and_search(self):
        command = Mock()
        empty = Mock()
        empty._view_scopes = {"all", "user"}
        empty._search_metadata = "empty app"
        empty._command_rows = []
        empty._app_switch = Mock()
        empty._app_expander = Mock()
        empty._app_header = Mock()
        empty._app_empty_container = Mock()
        empty.get_child.return_value = empty._app_expander
        app = Mock()
        app._view_scopes = {"all", "user", "system"}
        app._search_metadata = "example app"
        app._command_rows = [(command, "custom tool", {"all", "system"})]
        app._app_switch = Mock()
        app._app_expander = Mock()
        app._app_header = Mock()
        app._app_empty_container = Mock()
        app.get_child.return_value = app._app_expander
        stack, page = Mock(), Mock()
        rows = [empty, app]

        _update_app_list(rows, "", "all", False, stack, page)
        empty.set_visible.assert_called_with(False)
        empty._app_switch.set_sensitive.assert_called_with(False)
        app.set_visible.assert_called_with(True)
        app._app_switch.set_sensitive.assert_called_with(True)
        command.set_visible.assert_called_with(True)

        _update_app_list(rows, "", "user", True, stack, page)
        empty.set_visible.assert_called_with(True)
        app.set_visible.assert_called_with(True)
        app._app_switch.set_sensitive.assert_called_with(False)
        command.set_visible.assert_called_with(False)

        _update_app_list(rows, "CUSTOM", "system", False, stack, page)
        empty.set_visible.assert_called_with(False)
        app.set_visible.assert_called_with(True)
        command.set_visible.assert_called_with(True)

        _update_app_list(rows, "missing", "all", True, stack, page)
        empty.set_visible.assert_called_with(False)
        app.set_visible.assert_called_with(False)
        stack.set_visible_child_name.assert_called_with("empty")
        page.set_title.assert_called_with("No apps found")

    def test_expander_only_appears_when_selected_scope_has_commands(self):
        try:
            import gi

            gi.require_version("Gtk", "4.0")
            from gi.repository import Gtk
        except (ImportError, ValueError):
            self.skipTest("GTK 4 introspection is unavailable")
        if not Gtk.init_check():
            self.skipTest("GTK display is unavailable")

        row = Gtk.ListBoxRow()
        expander = Gtk.Expander()
        header = Gtk.Box()
        add_button = Gtk.Button(label="Add")
        header.append(add_button)
        expander.set_label_widget(header)
        command = Gtk.Label(label="custom")
        expander.set_child(command)
        row.set_child(expander)
        row._app_expander = expander
        row._app_header = header
        row._app_empty_container = _make_empty_app_container(Gtk)
        row._view_scopes = {"all", "user", "system"}
        row._search_metadata = "example"
        row._command_rows = [(command, "custom", {"all", "system"})]
        row._app_switch = Gtk.Switch()
        stack, page = Mock(), Mock()

        _update_app_list([row], "", "user", True, stack, page)
        self.assertIs(row.get_child(), row._app_empty_container)
        self.assertIs(header.get_parent(), row._app_empty_container)
        self.assertIs(add_button.get_parent(), header)
        self.assertFalse(row._app_switch.get_sensitive())
        placeholder = row._app_empty_container.get_first_child()
        self.assertEqual(placeholder.get_opacity(), 0)
        self.assertFalse(placeholder.get_focusable())
        self.assertFalse(placeholder.get_can_target())
        self.assertEqual(placeholder.get_accessible_role(), Gtk.AccessibleRole.PRESENTATION)

        _update_app_list([row], "", "system", True, stack, page)
        self.assertIs(row.get_child(), expander)
        self.assertIs(expander.get_label_widget(), header)
        self.assertTrue(row._app_switch.get_sensitive())
        self.assertTrue(command.get_visible())

        _update_app_list([row], "no match", "system", True, stack, page)
        self.assertIs(row.get_child(), expander)
        _update_app_list([row], "", "user", True, stack, page)
        self.assertIs(row.get_child(), row._app_empty_container)
        self.assertIs(add_button.get_parent(), header)

    def test_commandless_rows_align_with_expandable_rows(self):
        try:
            import gi

            gi.require_version("Gtk", "4.0")
            from gi.repository import Gtk
        except (ImportError, ValueError):
            self.skipTest("GTK 4 introspection is unavailable")
        if not Gtk.init_check():
            self.skipTest("GTK display is unavailable")

        original_direction = Gtk.Widget.get_default_direction()
        try:
            for direction in (Gtk.TextDirection.LTR, Gtk.TextDirection.RTL):
                Gtk.Widget.set_default_direction(direction)
                container = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
                rows, icons, buttons = [], [], []
                for scopes in ({"all", "system"}, {"all", "user", "system"}):
                    row = Gtk.ListBoxRow()
                    expander = Gtk.Expander()
                    header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
                    header.set_hexpand(True)
                    header.set_margin_start(8)
                    header.set_margin_end(8)
                    icon = Gtk.Image.new_from_icon_name("application-x-executable-symbolic")
                    icon.set_pixel_size(48)
                    title = Gtk.Label(label="Example")
                    title.set_hexpand(True)
                    button = Gtk.Button(label="Add")
                    for child in (icon, title, button):
                        header.append(child)
                    expander.set_label_widget(header)
                    command = Gtk.Label(label="command")
                    expander.set_child(command)
                    row.set_child(expander)
                    row._app_expander = expander
                    row._app_header = header
                    row._app_empty_container = _make_empty_app_container(Gtk)
                    row._view_scopes = {"all", "user", "system"}
                    row._search_metadata = "example"
                    row._command_rows = [(command, "command", scopes)]
                    row._app_switch = Gtk.Switch()
                    container.append(row)
                    rows.append(row)
                    icons.append(icon)
                    buttons.append(button)

                _update_app_list(rows, "", "user", True, Mock(), Mock())
                for width in (360, 720):
                    container.measure(Gtk.Orientation.VERTICAL, width)
                    container.allocate(width, 200, -1, None)
                    for widgets in (icons, buttons):
                        positions = []
                        for widget in widgets:
                            success, rect = widget.compute_bounds(container)
                            self.assertTrue(success)
                            positions.append(rect.origin.x)
                        self.assertEqual(positions[0], positions[1], (direction, width))
        finally:
            Gtk.Widget.set_default_direction(original_direction)

    def test_app_filter_preference_defaults_and_survives_reload(self):
        with tempfile.TemporaryDirectory() as config_home:
            with patch.dict(os.environ, {"XDG_CONFIG_HOME": config_home}):
                self.assertFalse(load_show_all_apps())
                save_show_all_apps(True)
                self.assertTrue(load_show_all_apps())
                save_show_all_apps(False)
                self.assertFalse(load_show_all_apps())

    def test_invalid_app_filter_preference_is_reported(self):
        with tempfile.TemporaryDirectory() as config_home:
            with patch.dict(os.environ, {"XDG_CONFIG_HOME": config_home}):
                save_show_all_apps(True)
                path = Path(config_home) / "flatpak-command-exporter" / "flatlink.json"
                path.write_text('{"show_all_apps": "yes"}', encoding="utf-8")
                with self.assertRaisesRegex(ValueError, "Invalid Flatlink preferences"):
                    load_show_all_apps()
                path.write_text("{", encoding="utf-8")
                with self.assertRaisesRegex(ValueError, "Could not read"):
                    load_show_all_apps()

    def test_app_filter_write_error_is_reported_and_preserves_value(self):
        with tempfile.TemporaryDirectory() as config_home:
            with patch.dict(os.environ, {"XDG_CONFIG_HOME": config_home}):
                save_show_all_apps(True)
                with patch("flatpak_command_exporter.gui.preferences.os.replace",
                           side_effect=OSError("write failed")):
                    with self.assertRaisesRegex(OSError, "write failed"):
                        save_show_all_apps(False)
                self.assertTrue(load_show_all_apps())

    def test_app_filter_choice_saves_then_updates_and_restores_on_error(self):
        choices = [Mock(), Mock()]
        on_change, report_error = Mock(), Mock()
        _connect_app_filter_choices(choices, False, on_change, report_error)
        select_all = choices[1].connect.call_args.args[1]
        choices[1].get_active.return_value = True
        with patch("flatpak_command_exporter.gui.application.save_show_all_apps") as save:
            select_all(choices[1])
            save.assert_called_once_with(True)
        on_change.assert_called_once_with(True)

        select_commands = choices[0].connect.call_args.args[1]
        choices[0].get_active.return_value = True
        error = OSError("write failed")
        with patch("flatpak_command_exporter.gui.application.save_show_all_apps",
                   side_effect=error):
            select_commands(choices[0])
        choices[1].set_active.assert_called_once_with(True)
        report_error.assert_called_once_with("Could not save app filter", error)
        on_change.assert_called_once_with(True)

    def test_real_gtk_filter_choices_keep_groups_independent(self):
        try:
            import gi

            gi.require_version("Gtk", "4.0")
            from gi.repository import Gtk
        except (ImportError, ValueError):
            self.skipTest("GTK 4 introspection is unavailable")
        if not Gtk.init_check():
            self.skipTest("GTK display is unavailable")

        _button, scopes, choices = _make_scope_filter_controls(Gtk, 1, False)
        on_change, report_error = Mock(), Mock()
        with tempfile.TemporaryDirectory() as config_home:
            with patch.dict(os.environ, {"XDG_CONFIG_HOME": config_home}):
                _connect_app_filter_choices(choices, False, on_change, report_error)
                choices[1].set_active(True)
                self.assertTrue(load_show_all_apps())
                self.assertTrue(scopes[1].get_active())
                on_change.assert_called_once_with(True)
                with patch("flatpak_command_exporter.gui.application.save_show_all_apps",
                           side_effect=OSError("write failed")):
                    choices[0].set_active(True)
                self.assertTrue(choices[1].get_active())
                self.assertFalse(choices[0].get_active())
                self.assertTrue(load_show_all_apps())
                report_error.assert_called_once()

    def test_header_controls_are_ordered_search_filter_hamburger(self):
        controls = Mock()
        gtk = SimpleNamespace(
            Box=Mock(return_value=controls),
            Orientation=SimpleNamespace(HORIZONTAL=object()),
        )
        search_button = object()
        filter_button = object()
        hamburger_button = object()

        result = _make_header_controls(
            gtk,
            search_button,
            filter_button,
            hamburger_button,
        )

        self.assertIs(result, controls)
        controls.append.assert_has_calls([
            call(search_button),
            call(filter_button),
            call(hamburger_button),
        ])

    def test_search_revealer_is_clamped_above_app_list(self):
        content = Mock()
        clamp = Mock()
        search_revealer = Mock()
        stack = Mock()
        gtk = SimpleNamespace(
            Box=Mock(return_value=content),
            Orientation=SimpleNamespace(VERTICAL=object()),
        )
        adw = SimpleNamespace(Clamp=Mock(return_value=clamp))

        result = _make_list_content(gtk, adw, search_revealer, stack)

        self.assertIs(result, content)
        search_revealer.set_margin_top.assert_called_once_with(12)
        search_revealer.set_margin_bottom.assert_called_once_with(4)
        search_revealer.set_margin_start.assert_called_once_with(12)
        search_revealer.set_margin_end.assert_called_once_with(12)
        search_revealer.set_hexpand.assert_called_once_with(True)
        clamp.set_child.assert_called_once_with(search_revealer)
        content.append.assert_has_calls([
            call(clamp),
            call(stack),
        ])

    def test_list_scroller_contains_clamped_list(self):
        list_box = Mock()
        clamp = Mock()
        scroller = Mock()
        gtk = SimpleNamespace(ScrolledWindow=Mock(return_value=scroller))
        adw = SimpleNamespace(Clamp=Mock(return_value=clamp))

        self.assertIs(_make_list_scroller(gtk, adw, list_box), scroller)
        clamp.set_child.assert_called_once_with(list_box)
        scroller.set_child.assert_called_once_with(clamp)
        scroller.set_vexpand.assert_called_once_with(True)

    def test_list_and_search_match_preferences_width_when_resized(self):
        try:
            import gi

            gi.require_version("Gtk", "4.0")
            gi.require_version("Adw", "1")
            from gi.repository import Adw, Gtk, Pango
        except (ImportError, ValueError):
            self.skipTest("GTK 4 and libadwaita introspection are unavailable")

        if not Gtk.init_check():
            self.skipTest("GTK display is unavailable")
        Adw.init()

        for width in (360, 720, 1400):
            with self.subTest(width=width):
                entry = Gtk.SearchEntry()
                revealer = Gtk.Revealer()
                revealer.set_child(entry)
                revealer.set_reveal_child(True)
                list_box = Gtk.ListBox()
                list_box.add_css_class("boxed-list")
                for side in ("top", "bottom", "start", "end"):
                    getattr(list_box, f"set_margin_{side}")(12)
                for _ in range(30):
                    label = Gtk.Label(label="A very long application name " * 8)
                    label.set_ellipsize(Pango.EllipsizeMode.END)
                    list_box.append(label)
                scroller = _make_list_scroller(Gtk, Adw, list_box)
                stack = Gtk.Stack()
                stack.add_named(scroller, "list")
                empty_page = Adw.StatusPage(title="Empty")
                stack.add_named(empty_page, "empty")
                content = _make_list_content(Gtk, Adw, revealer, stack)
                content.allocate(width, 600, -1, None)

                page = Adw.PreferencesPage()
                group = Adw.PreferencesGroup(title="Settings")
                group.add(Adw.ActionRow(title="Setting"))
                page.add(group)
                page.allocate(width, 600, -1, None)

                def bounds(widget, ancestor):
                    success, rect = widget.compute_bounds(ancestor)
                    self.assertTrue(success)
                    return rect.get_x(), rect.get_width()

                expected = bounds(group, page)
                self.assertEqual(bounds(list_box, content), expected)
                self.assertEqual(bounds(entry, content), expected)
                self.assertEqual(scroller.get_width(), width)
                self.assertGreater(
                    scroller.get_vadjustment().get_upper(),
                    scroller.get_vadjustment().get_page_size(),
                )
                stack.set_visible_child_name("empty")
                content.allocate(width, 600, -1, None)
                self.assertEqual(bounds(empty_page, content), (0.0, float(width)))


    def test_custom_aliases_are_discovered_without_a_manifest(self):
        class Ref:
            def get_name(self):
                return "org.example.App"

            def get_arch(self):
                return "x86_64"

            def get_branch(self):
                return "stable"

        installed_ref = _InstalledRef(
            Ref(), SimpleNamespace(), "/user/flatpak", "user"
        )
        with tempfile.TemporaryDirectory() as data_home:
            config = core.AliasConfig(data_home)
            config.set_custom_alias(
                "org.example.App", "custom-command", "custom app"
            )
            with (
                patch.object(
                    core, "_get_installed_refs", return_value=[installed_ref]
                ),
                patch.object(core, "_read_manifest_or_empty", return_value=None),
                patch.object(core, "load_metainfo", return_value=None),
            ):
                records = core.get_exported_aliases(
                    config, include_system=False
                )

        self.assertEqual(len(records), 1)
        self.assertEqual(records[0].alias, "custom-command")
        self.assertEqual(records[0].command, "custom app")
        self.assertTrue(records[0].custom)

    def test_user_custom_aliases_are_discovered_for_system_apps(self):
        class Ref:
            def get_name(self):
                return "org.example.SystemApp"

            def get_arch(self):
                return "x86_64"

            def get_branch(self):
                return "stable"

        installed_ref = _InstalledRef(
            Ref(), SimpleNamespace(), "/system/flatpak", "system"
        )
        with tempfile.TemporaryDirectory() as data_home:
            user_config = core.AliasConfig(data_home)
            system_config = core.AliasConfig(data_home, scope="system")
            user_config.set_custom_alias(
                "org.example.SystemApp", "user-command", "/app/bin/user"
            )
            config_factory = lambda scope="user": (
                system_config if scope == "system" else user_config
            )
            with (
                patch.object(core, "AliasConfig", side_effect=config_factory),
                patch.object(
                    core, "_get_installed_refs", return_value=[installed_ref]
                ),
                patch.object(
                    core,
                    "_read_manifest_or_empty",
                    return_value={"x-export-commands": {"system-command": "system"}},
                ),
                patch.object(core, "load_metainfo", return_value=None),
            ):
                records = core.get_exported_aliases(
                    user_config, include_system=True
                )

        user_record = next(
            record for record in records if record.alias == "user-command"
        )
        self.assertEqual(user_record.command, "/app/bin/user")
        self.assertEqual(user_record.installation_scope, "system")
        self.assertTrue(user_record.custom)
        self.assertTrue(user_record.configurable)

    def test_custom_alias_remove_button_uses_a_symbolic_icon(self):
        class Button:
            @classmethod
            def new_from_icon_name(cls, icon_name):
                button = cls()
                button.icon_name = icon_name
                return button

            def set_tooltip_text(self, text):
                self.tooltip = text

            def set_valign(self, alignment):
                self.alignment = alignment

            def update_property(self, properties, values):
                self.accessible_properties = (properties, values)

        gtk = SimpleNamespace(
            Button=Button,
            Align=SimpleNamespace(CENTER=object()),
            AccessibleProperty=SimpleNamespace(LABEL=object()),
        )

        button = _make_custom_alias_remove_button(
            SimpleNamespace(custom=True, configurable=True), gtk
        )

        self.assertEqual(button.icon_name, "edit-delete-symbolic")
        self.assertEqual(button.tooltip, "Remove custom alias")
        self.assertEqual(
            button.accessible_properties[1], ["Remove custom alias"]
        )
        self.assertIsNone(
            _make_custom_alias_remove_button(
                SimpleNamespace(custom=True, configurable=False), gtk
            )
        )

    def test_custom_alias_add_button_uses_the_adwaita_add_symbol(self):
        class Button:
            @classmethod
            def new_from_icon_name(cls, icon_name):
                button = cls()
                button.icon_name = icon_name
                return button

            def set_tooltip_text(self, text):
                self.tooltip = text

            def set_valign(self, alignment):
                self.alignment = alignment

            def update_property(self, properties, values):
                self.accessible_properties = (properties, values)

        record = SimpleNamespace(app_name="Example")
        gtk = SimpleNamespace(
            Button=Button,
            Align=SimpleNamespace(CENTER=object()),
            AccessibleProperty=SimpleNamespace(LABEL=object()),
        )

        button = _make_custom_alias_add_button(record, gtk)

        self.assertEqual(button.icon_name, "list-add-symbolic")
        self.assertEqual(button.tooltip, "Add custom command")
        self.assertEqual(
            button.accessible_properties[1],
            ["Add custom command for Example"],
        )

    def test_add_custom_alias_dialog_saves_command_and_external_alias(self):
        class Button:
            def __init__(self, label=None):
                self.label = label
                self.callbacks = {}

            def add_css_class(self, css_class):
                self.css_class = css_class

            def connect(self, signal, callback):
                self.callbacks[signal] = callback

            def set_sensitive(self, sensitive):
                self.sensitive = sensitive

        class Entry:
            def __init__(self):
                self.callbacks = {}
                self.text = ""

            def set_placeholder_text(self, placeholder):
                self.placeholder = placeholder

            def set_hexpand(self, expand):
                self.hexpand = expand

            def connect(self, signal, callback):
                self.callbacks[signal] = callback

            def get_text(self):
                return self.text

        class Box:
            def __init__(self, **kwargs):
                self.children = []

            def __getattr__(self, _name):
                return lambda *_args: None

            def append(self, child):
                self.children.append(child)

        class Label:
            def __init__(self, label):
                self.label = label

            def __getattr__(self, _name):
                return lambda *_args: None

        class HeaderBar:
            def set_title_widget(self, widget):
                self.title_widget = widget

            def pack_start(self, widget):
                self.start = widget

            def pack_end(self, widget):
                self.end = widget

        class Dialog:
            instances = []

            def __init__(self):
                self.instances.append(self)

            def close(self):
                self.closed = True

            def set_child(self, child):
                self.child = child

            def __getattr__(self, _name):
                return lambda *_args: None

        class ToolbarView:
            def add_top_bar(self, header):
                self.header = header

            def set_content(self, content):
                self.content = content

            def __getattr__(self, _name):
                return lambda *_args: None

        class WindowTitle:
            def __init__(self, **kwargs):
                self.kwargs = kwargs

        gtk = SimpleNamespace(
            Button=Button,
            Box=Box,
            Label=Label,
            Entry=Entry,
            Orientation=SimpleNamespace(VERTICAL=object()),
        )
        adw = SimpleNamespace(
            Dialog=Dialog,
            ToolbarView=ToolbarView,
            HeaderBar=HeaderBar,
            WindowTitle=WindowTitle,
        )
        config = Mock()
        custom_aliases = {}
        config.custom_aliases.side_effect = lambda _app_id: custom_aliases.copy()
        exporter = SimpleNamespace(config=config)

        def add_custom_alias(app_id, alias, command):
            custom_aliases[alias] = command

        exporter.add_custom_alias = Mock(side_effect=add_custom_alias)
        on_saved = Mock()
        report_error = Mock()
        record = SimpleNamespace(app_id="org.example.App", app_name="Example")

        _show_add_custom_alias_dialog(
            object(),
            record,
            exporter,
            on_saved,
            report_error,
            adw,
            gtk,
            SimpleNamespace(Error=Exception),
        )

        dialog = Dialog.instances[-1]
        form = dialog.child.content
        command_entry, alias_entry = form.children[2], form.children[4]
        command_entry.text = "/app/bin/example --option"
        alias_entry.text = "example"
        command_entry.callbacks["changed"](command_entry)
        alias_entry.callbacks["changed"](alias_entry)
        add_button = dialog.child.header.end
        self.assertTrue(add_button.sensitive)
        add_button.callbacks["clicked"](add_button)

        exporter.add_custom_alias.assert_called_once_with(
            "org.example.App", "example", "/app/bin/example --option"
        )
        self.assertTrue(dialog.closed)
        on_saved.assert_called_once_with(None)
        report_error.assert_not_called()

    def test_custom_alias_removal_requires_confirmation(self):
        class AlertDialog:
            instances = []

            def __init__(self, **kwargs):
                self.options = kwargs
                self.responses = []
                self.instances.append(self)

            def add_response(self, response, label):
                self.responses.append((response, label))

            def set_response_appearance(self, response, appearance):
                self.destructive_response = (response, appearance)

            def set_default_response(self, response):
                self.default_response = response

            def set_close_response(self, response):
                self.close_response = response

            def choose(self, parent, cancellable, callback):
                self.callback = callback

            def choose_finish(self, result):
                return result

        record = SimpleNamespace(
            app_id="org.example.App", alias="custom-command"
        )
        exporter = Mock()
        on_removed = Mock()
        report_error = Mock()
        adw = SimpleNamespace(
            AlertDialog=AlertDialog,
            ResponseAppearance=SimpleNamespace(DESTRUCTIVE=object()),
        )

        _confirm_custom_alias_removal(
            object(),
            record,
            exporter,
            on_removed,
            report_error,
            adw,
            SimpleNamespace(Error=Exception),
        )

        dialog = AlertDialog.instances[-1]
        self.assertEqual(dialog.default_response, "cancel")
        self.assertEqual(dialog.close_response, "cancel")
        self.assertEqual(dialog.destructive_response[0], "remove")
        dialog.callback(dialog, "cancel")
        exporter.remove_custom_alias.assert_not_called()
        on_removed.assert_not_called()
        dialog.callback(dialog, "remove")
        exporter.remove_custom_alias.assert_called_once_with(
            "org.example.App", "custom-command"
        )
        on_removed.assert_called_once_with(None)
        report_error.assert_not_called()

        removal_error = OSError("export failed")
        exporter.remove_custom_alias.side_effect = removal_error
        on_removed.reset_mock()
        dialog.callback(dialog, "remove")
        on_removed.assert_called_once_with(removal_error)
        report_error.assert_not_called()

    def test_aliases_by_scope_use_merged_and_installation_specific_refs(self):
        merged_records = [object()]
        user_records = [object()]
        system_records = [object()]
        calls = []

        def get_exported_aliases(
            *, include_system=True, scope=None, current_only=False
        ):
            calls.append((include_system, scope, current_only))
            if scope == "system":
                return system_records
            if scope == "user" and not include_system:
                return user_records
            return merged_records

        aliases_by_scope = get_aliases_by_scope(
            SimpleNamespace(get_exported_aliases=get_exported_aliases)
        )

        self.assertEqual(
            aliases_by_scope,
            {
                "all": merged_records,
                "user": user_records,
                "system": system_records,
            },
        )
        self.assertEqual(
            calls,
            [
                (True, None, True),
                (False, "user", True),
                (True, "system", True),
            ],
        )

    def test_group_app_aliases_creates_one_row_with_scope_specific_commands(self):
        user_record = SimpleNamespace(
            app_id="org.example.App",
            app_name="Example",
            arch="x86_64",
            branch="stable",
            installation_scope="user",
            alias="app-command",
        )
        system_record = SimpleNamespace(
            app_id="org.example.App",
            app_name="Example",
            arch="x86_64",
            branch="stable",
            installation_scope="system",
            alias="app-command",
        )

        groups = _group_app_aliases({
            "all": [user_record],
            "user": [user_record],
            "system": [system_record],
        })

        self.assertEqual(list(groups), ["org.example.App"])
        group = groups["org.example.App"]
        self.assertIs(group.record, user_record)
        self.assertEqual(group.scopes, {"all", "user", "system"})
        self.assertEqual(
            {
                record.installation_scope: scopes
                for _key, record, scopes in group.records
            },
            {
                "user": {"all", "user"},
                "system": {"system"},
            },
        )

    def test_commandless_apps_follow_preferred_refs_and_scope(self):
        class Ref:
            def __init__(self, app_id, branch):
                self.app_id, self.branch = app_id, branch

            def get_name(self):
                return self.app_id

            def get_arch(self):
                return "x86_64"

            def get_branch(self):
                return self.branch

        user_ref = Ref("org.example.Shared", "beta")
        system_ref = Ref("org.example.Shared", "stable")
        only_system = Ref("org.example.Empty", "stable")
        user_installation = SimpleNamespace(
            get_current_installed_app=lambda _app, _cancel: user_ref
        )
        system_installation = SimpleNamespace(
            get_current_installed_app=lambda app, _cancel: (
                system_ref if app == "org.example.Shared" else only_system
            )
        )
        user = _InstalledRef(user_ref, user_installation, "/user", "user")
        system = _InstalledRef(system_ref, system_installation, "/system", "system")
        empty = _InstalledRef(only_system, system_installation, "/system", "system")

        def refs(*, scope, include_system):
            if scope == "system":
                return [system, empty]
            return [user, system, empty] if include_system else [user]

        with (
            patch.object(gui_data, "_get_installed_refs", side_effect=refs),
            patch.object(gui_data, "load_metainfo", return_value=None),
        ):
            apps = get_apps_by_scope()

        self.assertEqual(
            [(app.app_id, app.branch, app.installation_scope) for app in apps["all"]],
            [("org.example.Shared", "beta", "user"),
             ("org.example.Empty", "stable", "system")],
        )
        self.assertEqual([app.app_id for app in apps["user"]], ["org.example.Shared"])
        self.assertEqual(
            [(app.app_id, app.branch) for app in apps["system"]],
            [("org.example.Shared", "stable"), ("org.example.Empty", "stable")],
        )
        groups = _group_app_aliases({"all": [], "user": [], "system": []}, apps)
        self.assertEqual(groups["org.example.Empty"].records, [])
        self.assertEqual(groups["org.example.Empty"].scopes, {"all", "system"})
        self.assertEqual(groups["org.example.Shared"].record, apps["all"][0])

    def test_commandless_app_remains_discoverable_after_custom_alias_removal(self):
        ref = SimpleNamespace(
            get_name=lambda: "org.example.Empty",
            get_arch=lambda: "x86_64",
            get_branch=lambda: "stable",
        )
        installation = SimpleNamespace(
            get_current_installed_app=lambda _app, _cancel: ref
        )
        installed = _InstalledRef(ref, installation, "/user", "user")
        with tempfile.TemporaryDirectory() as data_home:
            config = core.AliasConfig(data_home)
            exporter = FlatpakCommandExporter(config)
            with (
                patch.object(core, "_get_installed_refs", return_value=[installed]),
                patch.object(
                    gui_data, "_get_installed_refs",
                    side_effect=lambda *, scope, include_system: (
                        [] if scope == "system" else [installed]
                    ),
                ),
                patch.object(core, "_read_manifest_or_empty", return_value={}),
                patch.object(core, "load_metainfo", return_value=None),
                patch.object(gui_data, "load_metainfo", return_value=None),
                patch.object(api_exporter, "export_commands"),
                patch.object(api_exporter, "remove_launcher"),
            ):
                apps = get_apps_by_scope()

                def group():
                    aliases = exporter.get_exported_aliases(
                        include_system=False, current_only=True
                    )
                    return _group_app_aliases({"user": aliases}, apps)["org.example.Empty"]

                self.assertEqual(group().records, [])
                exporter.add_custom_alias("org.example.Empty", "tool", "/app/bin/tool")
                self.assertEqual([row[1].alias for row in group().records], ["tool"])
                exporter.remove_custom_alias("org.example.Empty", "tool")
                self.assertEqual(group().records, [])
                self.assertIn("user", group().scopes)

    def test_current_only_aliases_use_preferred_installation_and_current_ref(self):
        class Ref:
            def __init__(self, app_id, branch):
                self.app_id = app_id
                self.branch = branch

            def get_name(self):
                return self.app_id

            def get_arch(self):
                return "x86_64"

            def get_branch(self):
                return self.branch

        user_stable = Ref("app.shared", "stable")
        user_beta = Ref("app.shared", "beta")
        system_stable = Ref("app.shared", "stable")
        system_beta = Ref("app.shared", "beta")
        system_only = Ref("app.system-only", "stable")
        user_installation = SimpleNamespace(
            get_current_installed_app=lambda _app_id, _cancellable: None,
        )
        system_installation = SimpleNamespace(
            get_current_installed_app=lambda app_id, _cancellable: (
                system_stable if app_id == "app.shared" else None
            ),
        )
        installed_refs = [
            _InstalledRef(user_stable, user_installation, "/user", "user"),
            _InstalledRef(user_beta, user_installation, "/user", "user"),
            _InstalledRef(system_stable, system_installation, "/system", "system"),
            _InstalledRef(system_beta, system_installation, "/system", "system"),
            _InstalledRef(system_only, system_installation, "/system", "system"),
        ]

        def load_manifest(path, app_id, _arch, branch):
            return {
                "x-export-commands": {
                    f"{app_id}-{path}-{branch}": "command",
                },
            }

        with tempfile.TemporaryDirectory() as data_home:
            with (
                patch.dict(os.environ, {"XDG_DATA_HOME": data_home}),
                patch.object(core, "_get_installed_refs", return_value=installed_refs),
                patch.object(core, "_read_manifest_or_empty", side_effect=load_manifest),
                patch.object(core, "load_metainfo", return_value=None),
            ):
                merged_records = FlatpakCommandExporter().get_exported_aliases(
                    current_only=True
                )
                system_records = FlatpakCommandExporter().get_exported_aliases(
                    scope="system", current_only=True
                )

        self.assertEqual(
            [
                (record.app_id, record.branch, record.installation_scope)
                for record in merged_records
            ],
            [
                ("app.shared", "beta", "user"),
                ("app.system-only", "stable", "system"),
            ],
        )
        self.assertEqual(
            [
                (record.app_id, record.branch, record.installation_scope)
                for record in system_records
            ],
            [
                ("app.shared", "stable", "system"),
                ("app.system-only", "stable", "system"),
            ],
        )

    def test_app_switch_state_uses_all_command_states(self):
        records = [
            SimpleNamespace(
                app_id="org.example.App",
                alias="first",
                installation_scope="user",
                branch="stable",
            ),
            SimpleNamespace(
                app_id="org.example.App",
                alias="second",
                installation_scope="system",
                branch="beta",
            ),
            SimpleNamespace(
                app_id="org.example.App",
                alias="first",
                installation_scope="system",
                branch="stable",
            ),
        ]
        with tempfile.TemporaryDirectory() as data_home:
            config = core.AliasConfig(data_home)
            config.set_app_enabled("org.example.App", False)
            config.set_alias_enabled("org.example.App", "first", True)
            config.set_alias_enabled("org.example.App", "second", True)

            self.assertTrue(_app_commands_enabled(config, records))
            config.set_alias_enabled("org.example.App", "second", False)
            self.assertFalse(_app_commands_enabled(config, records))

            _set_app_commands_enabled(config, records, True)

            self.assertTrue(_app_commands_enabled(config, records))
            self.assertFalse(config.app_enabled("org.example.App"))

    def test_reset_factory_preferences_clears_app_and_alias_overrides(self):
        with tempfile.TemporaryDirectory() as data_home:
            config = core.AliasConfig(data_home)
            config.set_default_policy("none")
            config.set_app_enabled("org.example.Enabled", True)
            config.set_app_enabled("org.example.Disabled", False)
            config.set_alias_enabled("org.example.App", "command", False)
            config.set_custom_alias("org.example.App", "custom", "custom-command")

            default_policy = _reset_factory_preferences(config)

            self.assertEqual(default_policy, "all")
            self.assertEqual(config.default_policy(), "all")
            self.assertEqual(config.app_overrides(), {})
            self.assertIsNone(config.alias_enabled("org.example.App", "command"))
            self.assertEqual(
                config.custom_aliases("org.example.App"),
                {"custom": "custom-command"},
            )

    def test_reset_factory_preferences_uses_system_default(self):
        with tempfile.TemporaryDirectory() as data_home:
            config = core.AliasConfig(data_home, scope="system")
            config.set_default_policy("all")
            config.set_app_enabled("org.example.App", True)

            default_policy = _reset_factory_preferences(config)

            self.assertEqual(default_policy, "none")
            self.assertEqual(config.default_policy(), "none")
            self.assertEqual(config.app_overrides(), {})

    def test_app_ref_choices_merge_refs_by_app_id(self):
        records = [
            SimpleNamespace(
                app_id="org.example.App",
                app_name="Example",
                arch="x86_64",
                branch="stable",
                installation_scope="system",
                installation_path="/system",
                desktop_id="org.example.App.desktop",
                alias="first",
            ),
            SimpleNamespace(
                app_id="org.example.App",
                app_name="Example",
                arch="x86_64",
                branch="stable",
                installation_scope="system",
                installation_path="/system",
                desktop_id="org.example.App.desktop",
                alias="second",
            ),
            SimpleNamespace(
                app_id="org.example.App",
                app_name="Example",
                arch="aarch64",
                branch="beta",
                installation_scope="user",
                installation_path="/user",
                desktop_id="org.example.App.desktop",
                alias="first",
            ),
            SimpleNamespace(
                app_id="org.example.Other",
                app_name="Another",
                arch="x86_64",
                branch="stable",
                installation_scope="user",
                installation_path="/user",
                desktop_id="org.example.Other.desktop",
                alias="other",
            ),
        ]
        exporter = SimpleNamespace(
            get_exported_aliases=lambda: records,
        )

        choices = get_app_ref_choices(exporter)

        self.assertEqual(
            [label for label, _record in choices],
            [
                "Another (org.example.Other)",
                "Example (org.example.App)",
            ],
        )
        self.assertEqual(
            [
                (
                    record.installation_scope,
                    record.installation_path,
                    record.desktop_id,
                )
                for _label, record in choices
            ],
            [
                ("user", "/user", "org.example.Other.desktop"),
                ("user", "/user", "org.example.App.desktop"),
            ],
        )
        self.assertEqual(
            get_app_ref_choices(SimpleNamespace(
                get_exported_aliases=lambda: list(reversed(records))
            )),
            choices,
        )

    def test_override_row_shows_app_name_id_icon_and_remove_button(self):
        class ActionRow:
            def __init__(self, title, subtitle):
                self.title = title
                self.subtitle = subtitle
                self.prefixes = []
                self.suffixes = []

            def add_prefix(self, widget):
                self.prefixes.append(widget)

            def add_suffix(self, widget):
                self.suffixes.append(widget)

        icon = object()
        remove_button = object()
        adw = SimpleNamespace(ActionRow=ActionRow)

        row = _make_app_override_row(
            adw, "org.example.App", "Example", icon, remove_button
        )

        self.assertEqual(row.title, "Example")
        self.assertEqual(row.subtitle, "org.example.App")
        self.assertEqual(row.prefixes, [icon])
        self.assertEqual(row.suffixes, [remove_button])

    def test_chooser_labels_wrap_for_scalable_text(self):
        class Label:
            def set_xalign(self, value):
                self.xalign = value

            def set_hexpand(self, value):
                self.hexpand = value

            def set_wrap(self, value):
                self.wrap = value

            def set_wrap_mode(self, mode):
                self.wrap_mode = mode

        word_char = object()
        label = Label()

        _configure_responsive_label(
            label, SimpleNamespace(WrapMode=SimpleNamespace(WORD_CHAR=word_char))
        )

        self.assertEqual(label.xalign, 0)
        self.assertTrue(label.hexpand)
        self.assertTrue(label.wrap)
        self.assertIs(label.wrap_mode, word_char)

    def test_ellipsized_label_shows_full_text_only_when_clipped(self):
        class Layout:
            def __init__(self):
                self.ellipsized = False

            def is_ellipsized(self):
                return self.ellipsized

        class Label:
            def __init__(self):
                self.layout = Layout()
                self.callbacks = {}

            def set_xalign(self, alignment):
                self.xalign = alignment

            def set_hexpand(self, expand):
                self.hexpand = expand

            def set_ellipsize(self, mode):
                self.ellipsize = mode

            def set_has_tooltip(self, has_tooltip):
                self.has_tooltip = has_tooltip

            def connect(self, signal, callback):
                self.callbacks[signal] = callback

            def get_layout(self):
                return self.layout

        end = object()
        label = Label()
        full_text = "A very long application name"

        _configure_ellipsized_label(
            label,
            full_text,
            SimpleNamespace(EllipsizeMode=SimpleNamespace(END=end)),
        )

        self.assertEqual(label.xalign, 0)
        self.assertTrue(label.hexpand)
        self.assertIs(label.ellipsize, end)
        self.assertTrue(label.has_tooltip)

        tooltip = Mock()
        query_tooltip = label.callbacks["query-tooltip"]
        self.assertFalse(query_tooltip(label, 0, 0, False, tooltip))
        tooltip.set_text.assert_not_called()

        label.layout.ellipsized = True
        self.assertTrue(query_tooltip(label, 0, 0, False, tooltip))
        tooltip.set_text.assert_called_once_with(full_text)

    def test_accessible_label_sets_the_gtk_label_property(self):
        class Widget:
            def update_property(self, properties, values):
                self.accessible_properties = (properties, values)

        accessible_label = object()
        widget = Widget()

        set_accessible_label(
            widget,
            SimpleNamespace(
                AccessibleProperty=SimpleNamespace(LABEL=accessible_label)
            ),
            "Search apps and commands",
        )

        self.assertEqual(
            widget.accessible_properties,
            ([accessible_label], ["Search apps and commands"]),
        )

    def test_decorative_images_are_hidden_from_the_accessibility_tree(self):
        class Widget:
            def set_accessible_role(self, role):
                self.accessible_role = role

        presentation = object()
        widget = Widget()

        set_decorative(
            widget,
            SimpleNamespace(
                AccessibleRole=SimpleNamespace(PRESENTATION=presentation)
            ),
        )

        self.assertIs(widget.accessible_role, presentation)

    def test_override_action_buttons_use_symbolic_icons_and_accessible_labels(self):
        class Button:
            @classmethod
            def new_from_icon_name(cls, icon_name):
                button = cls()
                button.icon_name = icon_name
                return button

            def set_tooltip_text(self, text):
                self.tooltip = text

            def update_property(self, properties, values):
                self.accessible_properties = (properties, values)

            def set_valign(self, alignment):
                self.alignment = alignment

        accessible_label = object()
        center = object()
        gtk = SimpleNamespace(
            Button=Button,
            AccessibleProperty=SimpleNamespace(LABEL=accessible_label),
            Align=SimpleNamespace(CENTER=center),
        )

        buttons = [
            _make_icon_button(gtk, "list-add-symbolic", "Add app override"),
            _make_icon_button(
                gtk, "list-remove-symbolic", "Remove app override"
            ),
        ]

        self.assertEqual(
            [button.icon_name for button in buttons],
            ["list-add-symbolic", "list-remove-symbolic"],
        )
        self.assertEqual(
            [button.tooltip for button in buttons],
            ["Add app override", "Remove app override"],
        )
        self.assertEqual(
            [button.accessible_properties for button in buttons],
            [
                ([accessible_label], ["Add app override"]),
                ([accessible_label], ["Remove app override"]),
            ],
        )
        self.assertTrue(all(button.alignment is center for button in buttons))

    def test_app_selection_updates_marker_without_saving_override(self):
        class SelectionMark:
            def set_visible(self, visible):
                self.visible = visible

        selected_row = object()
        other_row = object()
        selected_mark = SelectionMark()
        other_mark = SelectionMark()
        save_override = Mock(return_value=True)

        _update_app_selection(
            selected_row,
            {
                selected_row: selected_mark,
                other_row: other_mark,
            },
        )

        save_override.assert_not_called()
        self.assertTrue(selected_mark.visible)
        self.assertFalse(other_mark.visible)

    def test_activating_app_ref_saves_override_once_and_closes_chooser(self):
        selected_row = object()
        save_override = Mock(return_value=True)
        close_chooser = Mock()

        _handle_app_selection(
            selected_row,
            {selected_row: SimpleNamespace(app_id="org.example.App")},
            False,
            save_override,
            close_chooser,
        )

        save_override.assert_called_once_with("org.example.App", False)
        close_chooser.assert_called_once_with()

    def test_failed_app_override_save_keeps_chooser_open(self):
        selected_row = object()
        save_override = Mock(return_value=False)
        close_chooser = Mock()

        _handle_app_selection(
            selected_row,
            {selected_row: SimpleNamespace(app_id="org.example.App")},
            True,
            save_override,
            close_chooser,
        )

        save_override.assert_called_once_with("org.example.App", True)
        close_chooser.assert_not_called()

    def test_current_user_ref_overrides_system_and_system_only_app_remains(self):
        class Ref:
            def __init__(self, app_id, branch="stable"):
                self.app_id = app_id
                self.branch = branch

            def get_name(self):
                return self.app_id

            def get_arch(self):
                return "x86_64"

            def get_branch(self):
                return self.branch

        user_refs = [Ref("app.override"), Ref("app.override", "beta")]
        system_refs = [
            Ref("app.override"),
            Ref("app.override", "beta"),
            Ref("app.system-only"),
        ]
        user_installation = SimpleNamespace()
        system_installation = SimpleNamespace()
        installed_refs = [
            *(
                _InstalledRef(ref, user_installation, "/user", "user")
                for ref in user_refs
            ),
            _InstalledRef(system_refs[-1], system_installation, "/system", "system"),
        ]

        def load_manifest(path, app_id, _arch, branch):
            return {"x-export-commands": {f"{app_id}-{path}-{branch}": "command"}}

        with tempfile.TemporaryDirectory() as data_home:
            with (
                patch.dict(os.environ, {"XDG_DATA_HOME": data_home}),
                patch.object(
                    core,
                    "_get_installed_refs",
                    return_value=installed_refs,
                ),
                patch.object(core, "_read_manifest_or_empty", side_effect=load_manifest),
                patch.object(core, "load_metainfo", return_value=None),
            ):
                records = FlatpakCommandExporter().get_exported_aliases()

        self.assertEqual(
            [
                (
                    record.app_id,
                    record.branch,
                    record.installation_path,
                    record.installation_scope,
                )
                for record in records
            ],
            [
                ("app.override", "stable", "/user", "user"),
                ("app.override", "beta", "/user", "user"),
                ("app.system-only", "stable", "/system", "system"),
            ],
        )

    def test_explicit_scope_uses_its_configuration(self):
        exporter = FlatpakCommandExporter()

        with patch.object(
            api_exporter, "get_exported_aliases", return_value=[]
        ) as lookup:
            exporter.get_exported_aliases(scope="system")

        config = lookup.call_args.args[0]
        self.assertEqual(config.scope, "system")
        self.assertFalse(lookup.call_args.kwargs["include_system"])
        self.assertEqual(lookup.call_args.kwargs["scope"], "system")

    def test_system_alias_enabled_state_comes_from_system_configuration(self):
        class Ref:
            def get_name(self):
                return "app.system"

            def get_arch(self):
                return "x86_64"

            def get_branch(self):
                return "stable"

        ref = Ref()
        installed_ref = _InstalledRef(ref, SimpleNamespace(), "/system", "system")
        with tempfile.TemporaryDirectory() as data_home:
            config = core.AliasConfig(data_home, scope="system")
            config.set_default_policy("none")
            config.set_custom_alias("app.system", "custom", "custom-command")
            with (
                patch.object(core, "_get_installed_refs", return_value=[installed_ref]),
                patch.object(
                    core,
                    "_read_manifest_or_empty",
                    return_value={"x-export-commands": {"alias": "command"}},
                ),
                patch.object(core, "load_metainfo", return_value=None),
            ):
                records = core.get_exported_aliases(config, scope="system")

        self.assertEqual(len(records), 2)
        custom_record = next(record for record in records if record.alias == "custom")
        self.assertEqual(custom_record.installation_scope, "system")
        self.assertTrue(custom_record.enabled)
        self.assertEqual(custom_record.command, "custom-command")
        self.assertTrue(custom_record.custom)
        manifest_record = next(
            record for record in records if record.alias == "alias"
        )
        self.assertFalse(manifest_record.enabled)


class DesktopIconTests(unittest.TestCase):
    def test_reads_icon_from_flatpak_exported_desktop_file(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            share_directory = Path(temporary_directory) / "share"
            applications = share_directory / "applications"
            applications.mkdir(parents=True)
            (applications / "app.test.desktop").write_text(
                "[Desktop Entry]\nType=Application\nIcon=app.test-icon\n",
                encoding="utf-8",
            )
            record = SimpleNamespace(
                app_id="app.test",
                desktop_id="app.test.desktop",
                installation_path="/not-used",
            )

            self.assertEqual(
                get_exported_icon(record, [str(Path(temporary_directory))]),
                "app.test-icon",
            )

    def test_missing_desktop_file_has_no_icon(self):
        record = SimpleNamespace(
            app_id="app.missing",
            desktop_id="app.missing.desktop",
            installation_path="/not-used",
        )

        self.assertIsNone(get_exported_icon(record, []))


class ProjectMetadataTests(unittest.TestCase):
    def test_reads_version_and_authors_from_project_file(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            project_file = Path(temporary_directory) / "pyproject.toml"
            project_file.write_text(
                '[project]\nversion = "1.2.3"\nauthors = '
                '[{name = "First Author"}, {name = "Second Author"}]\n',
                encoding="utf-8",
            )

            self.assertEqual(
                get_project_details(project_file),
                ("1.2.3", ("First Author", "Second Author")),
            )

    def test_existing_module_keeps_main_and_default_metadata_imports(self):
        project_file = Path(__file__).resolve().parents[1] / "pyproject.toml"

        self.assertTrue(callable(main))
        imported_module_file = Path(gui_data.__file__).resolve()
        source_directory = Path(__file__).resolve().parents[1] / "src"
        self.assertTrue(imported_module_file.is_relative_to(source_directory))
        self.assertEqual(get_project_details(), get_project_details(project_file))

    def test_existing_module_exports_desktop_file_helper(self):
        self.assertTrue(callable(find_desktop_file))


class MainMenuTests(unittest.TestCase):
    def test_settings_and_about_are_direct_menu_items_in_order(self):
        class Menu:
            def __init__(self):
                self.items = []

            def append(self, label, action):
                self.items.append((label, action))

        gio = SimpleNamespace(Menu=Menu)

        menu = create_main_menu(gio)

        self.assertEqual(
            menu.items,
            [("Settings", "app.settings"), ("About", "app.about")],
        )

    def test_module_launcher_calls_gui_main(self):
        with patch("flatpak_command_exporter.gui.main") as main:
            runpy.run_module(
                "flatpak_command_exporter.gui.__main__",
                run_name="__main__",
            )

        main.assert_called_once_with()


if __name__ == "__main__":
    unittest.main()