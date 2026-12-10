%global debug_package %{nil}

Name:           flatpak-command-exporter
Version:        %(python3 -c 'import tomllib; print(tomllib.load(open("pyproject.toml", "rb"))["project"]["version"])')
Release:        1%{?dist}
Summary:        Export commands provided by installed Flatpak applications
License:        MIT
URL:            https://github.com/kowalski7cc/flatpak-command-exporter
Source0:        %{name}-%{version}-%{release}.tar.xz
BuildArch:      noarch

BuildRequires:  flatpak-devel
BuildRequires:  pyproject-rpm-macros
BuildRequires:  systemd-rpm-macros
BuildRequires:  python3-devel
BuildRequires:  python3-shtab
BuildRequires:  gettext

Requires:       %{name}-cli = %{version}-%{release}
Requires:       %{name}-gui = %{version}-%{release}
Requires:       %{name}-service = %{version}-%{release}

%description
Metapackage installing the command-line interface, graphical interface, and
automatic service for Flatpak Command Exporter.

%package core
Summary:        Shared Python API for Flatpak Command Exporter
Requires:       flatpak
Requires:       flatpak-libs
Requires:       python3
Requires:       python3-gobject

%description core
Shared Python API and runtime for discovering and exporting commands from
installed Flatpak applications.

%package cli
Summary:        Command-line tools for Flatpak Command Exporter
Requires:       %{name}-core = %{version}-%{release}

%description cli
Command-line tools for inspecting and configuring exported Flatpak commands.

%package gui
Summary:        Graphical interface for Flatpak Command Exporter
Requires:       %{name}-core = %{version}-%{release}
Requires:       hicolor-icon-theme
Requires:       gtk4
# The GUI loads GTK and Adw through GObject introspection rather than ELF links.
Requires:       libadwaita

%description gui
Flatlink is the graphical interface for inspecting and configuring Flatpak
command exports.

%package service
Summary:        Automatic Flatpak command export service
Requires:       %{name}-core = %{version}-%{release}
%systemd_requires

%description service
System and per-user services that refresh exported commands when Flatpak
applications change.

%generate_buildrequires
%pyproject_buildrequires

%prep
%autosetup -n %{name}-%{version} -p1

%build
make translations
%pyproject_wheel
make completion

%install
%pyproject_install
install -Dpm 0644 build/bash-completion/flatshell \
    %{buildroot}%{_datadir}/bash-completion/completions/flatshell
%pyproject_save_files flatpak_command_exporter

install -Dpm 0644 src/flatpak_command_exporter/flatpak-exported-commands.sh \
    %{buildroot}%{_sysconfdir}/profile.d/flatpak-exported-commands.sh
install -Dpm 0644 service/flatpak-command-exporter-system.service \
    %{buildroot}%{_unitdir}/flatpak-command-exporter-system.service
install -Dpm 0644 service/flatpak-command-exporter-user.service \
    %{buildroot}%{_userunitdir}/flatpak-command-exporter-user.service
install -Dpm 0644 service/flatpak-command-exporter-system.preset \
    %{buildroot}%{_prefix}/lib/systemd/system-preset/80-flatpak-command-exporter.preset
install -Dpm 0644 service/flatpak-command-exporter-user.preset \
    %{buildroot}%{_prefix}/lib/systemd/user-preset/80-flatpak-command-exporter.preset

%check
PYTHONPATH=src %{python3} -m unittest discover -s tests -v

%post service
%systemd_post flatpak-command-exporter-system.service
%systemd_user_post flatpak-command-exporter-user.service

%preun service
%systemd_preun flatpak-command-exporter-system.service
%systemd_user_preun flatpak-command-exporter-user.service
if [ "$1" -eq 0 ]; then
    %{__python3} -c 'from flatpak_command_exporter.api.launchers import cleanup_generated_launchers_for_uninstall; cleanup_generated_launchers_for_uninstall()'
fi

%postun service
%systemd_postun flatpak-command-exporter-system.service
%systemd_user_postun flatpak-command-exporter-user.service

%files
%doc README.md
%license LICENSE

%files core -f %{pyproject_files}
%license LICENSE
%exclude %{python3_sitelib}/flatpak_command_exporter/__main__.py
%exclude %{python3_sitelib}/flatpak_command_exporter/cli.py
%exclude %{python3_sitelib}/flatpak_command_exporter/cli_parser.py
%exclude %{python3_sitelib}/flatpak_command_exporter/profile.py
%exclude %{python3_sitelib}/flatpak_command_exporter/system_export.py
%exclude %{python3_sitelib}/flatpak_command_exporter/service/
%exclude %{python3_sitelib}/flatpak_command_exporter/gui/
%exclude %{python3_sitelib}/flatpak_command_exporter/flatpak-exported-commands.sh
%exclude %{_bindir}/flatshell
%exclude %{_bindir}/flatlink
%exclude %{_datadir}/bash-completion/completions/flatshell
%exclude %{_datadir}/applications/xyz.kowalski7cc.flatpak-command-exporter.desktop
%exclude %{_datadir}/metainfo/xyz.kowalski7cc.flatpak-command-exporter.metainfo.xml
%exclude %{_datadir}/icons/hicolor/scalable/apps/xyz.kowalski7cc.flatpak-command-exporter.svg
%exclude %{_datadir}/icons/hicolor/symbolic/apps/xyz.kowalski7cc.flatpak-command-exporter-symbolic.svg

%files cli
%license LICENSE
%{python3_sitelib}/flatpak_command_exporter/__main__.py
%{python3_sitelib}/flatpak_command_exporter/cli.py
%{python3_sitelib}/flatpak_command_exporter/cli_parser.py
%{python3_sitelib}/flatpak_command_exporter/profile.py
%{python3_sitelib}/flatpak_command_exporter/flatpak-exported-commands.sh
%{_bindir}/flatshell
%{_datadir}/bash-completion/completions/flatshell

%files service
%license LICENSE
%{python3_sitelib}/flatpak_command_exporter/system_export.py
%{python3_sitelib}/flatpak_command_exporter/service/
%config(noreplace) %{_sysconfdir}/profile.d/flatpak-exported-commands.sh
%{_unitdir}/flatpak-command-exporter-system.service
%{_prefix}/lib/systemd/system-preset/80-flatpak-command-exporter.preset
%{_userunitdir}/flatpak-command-exporter-user.service
%{_prefix}/lib/systemd/user-preset/80-flatpak-command-exporter.preset

%files gui
%license LICENSE
%{python3_sitelib}/flatpak_command_exporter/gui/
%{_bindir}/flatlink
%{_datadir}/applications/xyz.kowalski7cc.flatpak-command-exporter.desktop
%{_datadir}/metainfo/xyz.kowalski7cc.flatpak-command-exporter.metainfo.xml
%{_datadir}/icons/hicolor/scalable/apps/xyz.kowalski7cc.flatpak-command-exporter.svg
%{_datadir}/icons/hicolor/symbolic/apps/xyz.kowalski7cc.flatpak-command-exporter-symbolic.svg

%changelog
* Thu Dec 10 2026 Kowalski Dragon <kowalski7cc@users.noreply.github.com> - 0.19.2-1
- Release 0.19.2.

* Wed Dec 02 2026 Kowalski Dragon <kowalski7cc@users.noreply.github.com> - 0.19.1-1
- Release 0.19.1.

* Tue Dec 01 2026 Kowalski Dragon <kowalski7cc@users.noreply.github.com> - 0.19.0-1
- Release 0.19.0.

* Sat Nov 21 2026 Kowalski Dragon <kowalski7cc@users.noreply.github.com> - 0.18.2-1
- Release 0.18.2.

* Fri Nov 13 2026 Kowalski Dragon <kowalski7cc@users.noreply.github.com> - 0.18.1-1
- Release 0.18.1.

* Wed Nov 11 2026 Kowalski Dragon <kowalski7cc@users.noreply.github.com> - 0.18.0-1
- Release 0.18.0.

* Tue Nov 10 2026 Kowalski Dragon <kowalski7cc@users.noreply.github.com> - 0.17.0-1
- Release 0.17.0.

* Tue Nov 10 2026 Kowalski Dragon <kowalski7cc@users.noreply.github.com> - 0.16.2-1
- Release 0.16.2.

* Tue Nov 10 2026 Kowalski Dragon <kowalski7cc@users.noreply.github.com> - 0.16.1-1
- Release 0.16.1.

* Sat Nov 07 2026 Kowalski Dragon <kowalski7cc@users.noreply.github.com> - 0.16.0-1
- Release 0.16.0.

* Fri Nov 06 2026 Kowalski Dragon <kowalski7cc@users.noreply.github.com> - 0.15.0-1
- Release 0.15.0.

* Fri Nov 06 2026 Kowalski Dragon <kowalski7cc@users.noreply.github.com> - 0.14.2-1
- Release 0.14.2.

* Fri Nov 06 2026 Kowalski Dragon <kowalski7cc@users.noreply.github.com> - 0.14.1-1
- Release 0.14.1.

* Fri Nov 06 2026 Kowalski Dragon <kowalski7cc@users.noreply.github.com> - 0.14.0-1
- Release 0.14.0.

* Fri Nov 06 2026 Kowalski Dragon <kowalski7cc@users.noreply.github.com> - 0.13.0-1
- Release 0.13.0.

* Fri Nov 06 2026 Kowalski Dragon <kowalski7cc@users.noreply.github.com> - 0.12.0-1
- Release 0.12.0.

* Fri Nov 06 2026 Kowalski Dragon <kowalski7cc@users.noreply.github.com> - 0.11.1-1
- Release 0.11.1.

* Fri Nov 06 2026 Kowalski Dragon <kowalski7cc@users.noreply.github.com> - 0.11.0-1
- Release 0.11.0.

* Fri Nov 06 2026 Kowalski Dragon <kowalski7cc@users.noreply.github.com> - 0.10.1-1
- Release 0.10.1.

* Fri Nov 06 2026 Kowalski Dragon <kowalski7cc@users.noreply.github.com> - 0.10.0-1
- Release 0.10.0.

* Fri Nov 06 2026 Kowalski Dragon <kowalski7cc@users.noreply.github.com> - 0.9.1-1
- Release 0.9.1.

* Fri Nov 06 2026 Kowalski Dragon <kowalski7cc@users.noreply.github.com> - 0.9.0-1
- Release 0.9.0.

* Fri Nov 06 2026 Kowalski Dragon <kowalski7cc@users.noreply.github.com> - 0.8.0-1
- Release 0.8.0.

* Thu Nov 05 2026 Kowalski Dragon <kowalski7cc@users.noreply.github.com> - 0.6.0-1
- Add Fedora RPM packages
