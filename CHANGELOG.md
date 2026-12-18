# Changelog

## 0.3.0 — 2026-12-18

- Runs as a Flatpak: inside the sandbox the top processes and disk space
  of the host are read through `flatpak-spawn --host`, and "start at
  login" goes through the Background portal
- The desktop file and icon are named after the application ID
  (`io.github.DeltaSoft_Amiga.deskmeter`)
- Screenshots in the AppStream metadata

## 0.2.2 — 2026-12-18

- New AppStream ID `io.github.DeltaSoft_Amiga.deskmeter`; the old
  `io.github.deskmeter.DeskMeter` is listed as replaced
- The weather services get the project's real homepage in the User-Agent
- Packaging ready for the Debian and Fedora archives

## 0.2.1 — 2026-12-17

- Indicators appear on a widget in the order they are ticked in
  Settings → Widget

## 0.2.0 — 2026-12-16

- Several widgets, each with its own indicators, styles and theme
- Multi-monitor support and "show on all workspaces"
- Disk health (SMART) through udisks2, with self-tests
- Weather from Open-Meteo, MET Norway, OpenWeatherMap or wttr.in
- Smart alerts as desktop notifications
- Now playing (MPRIS) and audio level meter
- Greek translation
- Packages for Debian/Ubuntu, Fedora/openSUSE and Arch
