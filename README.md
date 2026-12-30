# DeskMeter

Borderless widgets for your Linux desktop: system monitor, disk health
(SMART), weather, clock, now playing and smart alerts. It works on XFCE,
GNOME, KDE Plasma, Cinnamon, MATE, LXQt and other desktops.

## Indicators

| Indicator | Styles |
|---|---|
| Clock | Digital · Analog · Bar |
| Weather | Card · Bar · Forecast (3 days) |
| CPU, GPU, RAM, VRAM, Network | Graph · Bar · Ring · Gauge (needle dial) |
| CPU cores | Columns · Heat map |
| Disks (space, read/write speed) | List · Graph |
| Disk health (SMART) | List · Bar |
| Battery (laptops) | Bar · Ring · Gauge |
| Fans | List |
| Top processes | By CPU · By memory |
| System info (OS, kernel, uptime, load) | List · Bar |
| Now playing (any MPRIS player, with buttons) | Card · Bar |
| Audio level | Bars · Gauge (analog VU meters) |

Each indicator has its own style. You can show any number of indicators, in
any order, on any number of widgets. Indicators shown as rings, gauges or
analog clocks are placed side by side as tiles. Indicators for hardware a
computer does not have, such as a battery or fans, are hidden.

There are six colour themes: Midnight, Light, Glass, Neon, Phosphor and
Sunset. Each widget has its own theme.

## Using it

- Drag a widget with the left mouse button.
- Right-click a widget for:
  - quick toggles: lock position, indicators, theme
  - **Settings…**
  - **New widget** and **Remove this widget**
- The settings window has five tabs:
  - **Widget**: show, hide, order and style its indicators; theme, size,
    opacity and layer; which monitors it shows on and whether it shows on
    all workspaces
  - **General**: language (English, Ελληνικά or the system's), update
    interval (the battery can have a slower one), graphics card, 24-hour clock,
    start at login
  - **Weather**: source, location, units
  - **Alerts**: notification limits
  - **Disks**: which filesystems to show, SMART details and self-tests
- With more than one monitor, pick the monitors a widget shows on, in
  *Settings → Widget* or in the right-click menu. Each monitor you pick gets
  a copy of the widget at the same spot. Drag any copy and the others move
  with it. When a monitor is unplugged its copy goes away, and it comes back
  when you plug the monitor in again.
- *Show on all workspaces* is on by default. Turn it off to keep a widget on
  the workspace it is on.
- Each launch brings the widgets to the front for a few seconds, so you can
  always find them.
- Settings are stored in `~/.config/deskmeter/config.json`. Only your user can
  read this file, because it may hold a weather API key.

## Smart alerts

DeskMeter sends a desktop notification when:

- the CPU or GPU is too hot
- RAM is nearly full
- a disk is nearly full
- the battery is low
- a disk's SMART health gets worse
- rain is likely in the next 3 hours

An alert fires only after the problem has lasted a few seconds, and it
repeats at most every 15 minutes. While an alert is active, the indicator it
concerns turns red. Set the limits in *Settings → Alerts*.

## Disk health (SMART)

SMART data is read through **udisks2**, which ships with every major
desktop, so no administrator rights or extra packages are needed. SATA/ATA
and NVMe drives are supported (NVMe needs udisks2 2.10 or newer).

Each drive is rated **OK**, **Warning** or **Failing**:

- **Failing**: the drive reports imminent failure, a critical NVMe
  warning, or its spare blocks are below the threshold.
- **Warning**: bad sectors, failing attributes, media errors, more than
  90% of rated life used, above warning temperature, or a failed self-test.

The rating comes with the temperature, power-on hours and NVMe wear. Run a
short self-test from *Settings → Disks*; it asks for the administrator
password through polkit.

## Weather

Choose a source in *Settings → Weather* and search for your city:

| Source | API key | Notes |
|---|---|---|
| Open-Meteo (default) | no | free, good worldwide |
| MET Norway (yr.no) | no | excellent in Europe |
| OpenWeatherMap | yes (free sign-up) | paste your own key |
| wttr.in | no | simple |

Your coordinates are rounded to about 1 km before they are sent to the source
you picked. City search uses the Open-Meteo geocoding service.

## GPU support

| GPU / driver | Usage | Temperature | VRAM |
|---|---|---|---|
| NVIDIA, proprietary driver | ✅ | ✅ | ✅ |
| NVIDIA, nouveau | — | — | — |
| AMD, amdgpu | ✅ | ✅ | ✅ |
| Intel, i915 (integrated, Arc) | ✅ with permission (below), otherwise frequency | if the driver provides it | — |
| Intel, xe | frequency | if the driver provides it | — |

On machines with several GPUs, choose one in *Settings → General*.

**Intel GPU usage** is read from the kernel's i915 performance counters.
Most distributions only allow that for administrators. To allow it for every
program, run:

```sh
echo 'kernel.perf_event_paranoid = 0' | sudo tee /etc/sysctl.d/60-deskmeter.conf
sudo sysctl --system
```

## Install

### Packages

Download the package for your distribution from the
[latest release](https://github.com/DeltaSoft-Amiga/deskmeter/releases/latest):

| Distribution | Package | Install with |
|---|---|---|
| Debian / Ubuntu / Mint | `deskmeter_*_all.deb` | `sudo apt install ./deskmeter_*_all.deb` |
| Fedora / openSUSE | `deskmeter-*.noarch.rpm` | `sudo dnf install ./deskmeter-*.noarch.rpm` |
| Arch / Manjaro | `deskmeter-*-any.pkg.tar.zst` | `sudo pacman -U deskmeter-*-any.pkg.tar.zst` |

The package manager installs everything DeskMeter needs.

On Ubuntu 24.04 and newer you can also install it from the PPA, which keeps
it up to date:

```sh
sudo add-apt-repository ppa:j-georkas/deskmeter
sudo apt install deskmeter
```

On Fedora you can also install it from COPR, which keeps it up to date:

```sh
sudo dnf copr enable blackman/deskmeter
sudo dnf install deskmeter
```

### From source

```sh
git clone https://github.com/DeltaSoft-Amiga/deskmeter.git
cd deskmeter
./install.sh               # for your user only (~/.local)
sudo ./install.sh --system # or for every user (/usr/local)
```

If something is missing, the installer prints the command for your
distribution. These are the packages it needs:

| Distribution | Packages |
|---|---|
| Debian / Ubuntu / Mint | `python3-gi python3-gi-cairo gir1.2-gtk-3.0 python3-psutil gir1.2-gstreamer-1.0 gstreamer1.0-plugins-good gstreamer1.0-pulseaudio` |
| Fedora | `python3-gobject gtk3 python3-psutil gstreamer1-plugins-good` |
| Arch / Manjaro | `python-gobject python-cairo gtk3 python-psutil gst-plugins-good` |
| openSUSE | `python3-gobject python3-gobject-cairo python3-gobject-Gdk typelib-1_0-Gtk-3_0 python3-psutil gstreamer-plugins-good` |

The GStreamer packages are needed only for the audio meter. Disk health uses
udisks2, which desktops already include.

To update, run `./install.sh` again. Then quit DeskMeter (right-click →
*Quit*) and start it again. Settings from version 0.1 are carried over
automatically.

To uninstall, run `./install.sh --uninstall`. Add `--system` if you installed for every user.

To run it without installing, use `cd src && python3 -m deskmeter`.

Packagers can use `make install PREFIX=/usr DESTDIR=...`. Ready-made
packaging is in `debian/`, `packaging/rpm/` and `packaging/arch/`.

## Notes

- **Wayland**: Wayland does not let ordinary windows choose their own position.
  DeskMeter therefore runs through XWayland, which every major desktop ships.
  To force native Wayland, start it with `GDK_BACKEND=wayland`.
- **Transparency** needs a compositor. Without a compositor the background is
  drawn opaque.
- **Audio meter**: it reads only the level of the default output's monitor
  through PulseAudio or PipeWire. Nothing is recorded.
- **Now playing** downloads album art from the address the player gives,
  which is often the streaming service's server.

## Releasing

1. Set the new version in `src/deskmeter/__init__.py`, `pyproject.toml`,
   `debian/changelog`, `packaging/rpm/deskmeter.spec`, `packaging/arch/PKGBUILD`
   and the `<releases>` list in `data/io.github.DeltaSoft_Amiga.deskmeter.metainfo.xml`.
2. Commit, then tag and push: `git tag v0.3.0 && git push origin main v0.3.0`.

GitHub Actions builds the `.deb`, `.rpm`, Arch package and source tarball
and attaches them to a new release.

3. Run `make ppa` to upload the source package to the Ubuntu PPA (it needs
   `dput` and the GPG key registered on Launchpad), and start a COPR build
   with `copr-cli build-package blackman/deskmeter --name deskmeter`.

## License

MIT
