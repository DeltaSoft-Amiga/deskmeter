Name:           deskmeter
Version:        0.3.0
Release:        1%{?dist}
Summary:        System monitor, weather and clock widgets for the desktop
License:        MIT
URL:            https://github.com/DeltaSoft-Amiga/deskmeter
Source0:        %{url}/archive/v%{version}/%{name}-%{version}.tar.gz
BuildArch:      noarch

BuildRequires:  make
BuildRequires:  python3-devel
BuildRequires:  desktop-file-utils
BuildRequires:  libappstream-glib

# The bytecode in the private directory is built for this Python.
Requires:       python(abi) = %{python3_version}
Requires:       python3-gobject
Requires:       python3-psutil
Requires:       gtk3
Recommends:     udisks2
Recommends:     gstreamer1-plugins-good

%description
DeskMeter puts borderless widgets on the Linux desktop: CPU, GPU, RAM, VRAM,
network, disks and their SMART health, battery, fans, top processes, clock,
weather, now playing and an audio level meter. Smart alerts send a desktop
notification when a reading crosses a limit.

%prep
%autosetup

%build
# Pure Python, nothing to build.

%install
%make_install PREFIX=%{_prefix} PYTHON=%{python3}
# The modules live in a private directory, not in site-packages.
%py_byte_compile %{python3} %{buildroot}%{_datadir}/%{name}/

%check
desktop-file-validate %{buildroot}%{_datadir}/applications/io.github.DeltaSoft_Amiga.deskmeter.desktop
appstream-util validate-relax --nonet %{buildroot}%{_metainfodir}/*.metainfo.xml

%files
%license LICENSE
%doc README.md
%{_bindir}/%{name}
%{_datadir}/%{name}/
%{_datadir}/applications/io.github.DeltaSoft_Amiga.deskmeter.desktop
%{_datadir}/icons/hicolor/scalable/apps/io.github.DeltaSoft_Amiga.deskmeter.svg
%{_metainfodir}/io.github.DeltaSoft_Amiga.deskmeter.metainfo.xml
%{_mandir}/man1/%{name}.1*

%changelog
* Fri Dec 18 2026 J. Georkas <j.georkas@gmail.com> - 0.3.0-1
- Runs as a Flatpak; desktop file and icon named after the application ID

* Fri Dec 18 2026 J. Georkas <j.georkas@gmail.com> - 0.2.2-1
- New AppStream ID io.github.DeltaSoft_Amiga.deskmeter
- Byte-compile the private Python modules; require the matching python(abi)

* Thu Dec 17 2026 J. Georkas <j.georkas@gmail.com> - 0.2.1-1
- Indicators appear in the order they are ticked in Settings

* Wed Dec 16 2026 J. Georkas <j.georkas@gmail.com> - 0.2.0-1
- First packaged release
