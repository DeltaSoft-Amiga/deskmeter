Name:           deskmeter
Version:        0.2.1
Release:        1%{?dist}
Summary:        System monitor, weather and clock widgets for the desktop
License:        MIT
URL:            https://github.com/DeltaSoft-Amiga/deskmeter
Source0:        %{url}/archive/v%{version}/%{name}-%{version}.tar.gz
BuildArch:      noarch

BuildRequires:  make
BuildRequires:  desktop-file-utils
BuildRequires:  libappstream-glib

Requires:       python3 >= 3.8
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

%check
desktop-file-validate %{buildroot}%{_datadir}/applications/%{name}.desktop
appstream-util validate-relax --nonet %{buildroot}%{_metainfodir}/*.metainfo.xml

%files
%license LICENSE
%doc README.md
%{_bindir}/%{name}
%{_datadir}/%{name}/
%{_datadir}/applications/%{name}.desktop
%{_datadir}/icons/hicolor/scalable/apps/%{name}.svg
%{_metainfodir}/io.github.deskmeter.DeskMeter.metainfo.xml
%{_mandir}/man1/%{name}.1*

%changelog
* Thu Dec 17 2026 DeltaSoft-Amiga <DeltaSoft-Amiga@users.noreply.github.com> - 0.2.1-1
- Indicators appear in the order they are ticked in Settings

* Wed Dec 16 2026 DeltaSoft-Amiga <DeltaSoft-Amiga@users.noreply.github.com> - 0.2.0-1
- First packaged release
