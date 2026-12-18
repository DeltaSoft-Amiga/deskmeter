#!/bin/sh
# DeskMeter installer.
#   ./install.sh               install for the current user (~/.local)
#   sudo ./install.sh --system install for all users (/usr/local)
#   ./install.sh --uninstall   remove (add --system for a system install)
set -eu

APP=deskmeter
APPID=io.github.DeltaSoft_Amiga.deskmeter
HERE=$(cd "$(dirname "$0")" && pwd)
PREFIX="$HOME/.local"
ACTION=install

for arg in "$@"; do
    case "$arg" in
        --system) PREFIX=/usr/local ;;
        --prefix=*) PREFIX=${arg#--prefix=} ;;
        --uninstall) ACTION=uninstall ;;
        -h|--help) sed -n '2,6p' "$0"; exit 0 ;;
        *) echo "Unknown option: $arg" >&2; exit 2 ;;
    esac
done

LIBDIR="$PREFIX/lib/$APP"
BINDIR="$PREFIX/bin"
APPDIR="$PREFIX/share/applications"
ICONDIR="$PREFIX/share/icons/hicolor/scalable/apps"

if [ "$ACTION" = uninstall ]; then
    rm -rf "$LIBDIR"
    rm -f "$BINDIR/$APP" "$APPDIR/$APPID.desktop" "$ICONDIR/$APPID.svg" \
          "$APPDIR/$APP.desktop" "$ICONDIR/$APP.svg"
    rm -f "${XDG_CONFIG_HOME:-$HOME/.config}/autostart/$APP.desktop"
    echo "DeskMeter removed. Settings are kept in ${XDG_CONFIG_HOME:-$HOME/.config}/$APP"
    exit 0
fi

# ---------------------------------------------------------------- dependencies
missing=""
python3 -c 'import gi; gi.require_version("Gtk", "3.0"); from gi.repository import Gtk' 2>/dev/null \
    || missing="$missing gtk"
python3 -c 'import gi; gi.require_foreign("cairo")' 2>/dev/null || missing="$missing cairo"
python3 -c 'import psutil' 2>/dev/null || missing="$missing psutil"
audio_ok=yes
python3 -c '
import gi; gi.require_version("Gst", "1.0"); from gi.repository import Gst; Gst.init(None)
assert Gst.ElementFactory.find("pulsesrc") and Gst.ElementFactory.find("level")' 2>/dev/null \
    || audio_ok=no

if [ -n "$missing" ] || [ "$audio_ok" = no ]; then
    . /etc/os-release 2>/dev/null || true
    case " ${ID:-} ${ID_LIKE:-} " in
        *" debian "*|*" ubuntu "*)
            cmd="sudo apt install python3-gi python3-gi-cairo gir1.2-gtk-3.0 python3-psutil gir1.2-gstreamer-1.0 gstreamer1.0-plugins-good gstreamer1.0-pulseaudio" ;;
        *" fedora "*|*" rhel "*)
            cmd="sudo dnf install python3-gobject gtk3 python3-psutil gstreamer1-plugins-good" ;;
        *" arch "*)
            cmd="sudo pacman -S --needed python-gobject python-cairo gtk3 python-psutil gst-plugins-good" ;;
        *" suse "*|*" opensuse "*)
            cmd="sudo zypper install python3-gobject python3-gobject-cairo python3-gobject-Gdk typelib-1_0-Gtk-3_0 python3-psutil gstreamer-plugins-good" ;;
        *)
            cmd="install PyGObject (GTK 3 + cairo), python psutil and GStreamer good plugins with your package manager" ;;
    esac
    if [ -n "$missing" ]; then
        echo "Missing required components:$missing"
        echo "Install them with:"
        echo "  $cmd"
        exit 1
    fi
    echo "Note: the audio meter needs the GStreamer 'pulse' and 'level' plugins:"
    echo "  $cmd"
    echo "Continuing without it."
fi

# --------------------------------------------------------------------- install
mkdir -p "$LIBDIR" "$BINDIR" "$APPDIR" "$ICONDIR"
rm -rf "$LIBDIR/$APP"
cp -r "$HERE/src/$APP" "$LIBDIR/$APP"
find "$LIBDIR" -name __pycache__ -type d -prune -exec rm -rf {} +

cat > "$BINDIR/$APP" <<EOF
#!/bin/sh
PYTHONPATH="$LIBDIR\${PYTHONPATH:+:\$PYTHONPATH}" exec python3 -m $APP "\$@"
EOF
chmod 755 "$BINDIR/$APP"

rm -f "$APPDIR/$APP.desktop" "$ICONDIR/$APP.svg"   # names used before 0.3.0
sed "s|^Exec=.*|Exec=$BINDIR/$APP|" "$HERE/data/$APPID.desktop" > "$APPDIR/$APPID.desktop"
cp "$HERE/data/$APPID.svg" "$ICONDIR/$APPID.svg"
command -v update-desktop-database >/dev/null && update-desktop-database "$APPDIR" 2>/dev/null || true
command -v gtk-update-icon-cache >/dev/null && \
    gtk-update-icon-cache -q "$PREFIX/share/icons/hicolor" 2>/dev/null || true

echo "DeskMeter installed in $PREFIX."
echo "Start it from the applications menu or run: $BINDIR/$APP"
echo "Right-click the widget for settings (lock position, sections, start at login...)."
