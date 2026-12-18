#!/bin/sh
# Upload DeskMeter's source package to a Launchpad PPA, once for each Ubuntu
# series; Launchpad then builds the .deb for each one.
#
#   make ppa                                  (or packaging/ppa.sh)
#   PPA=ppa:user/name SERIES="noble" REV=2 make ppa
#
# Each series gets version VERSION+SERIESREV (e.g. 0.2.1+noble1), so it sorts
# above a plain VERSION .deb and the series sort in release order. Raise REV
# to upload the same VERSION again. Needs dpkg-dev, dput and a GPG key
# registered on Launchpad (DEBSIGN_KEY, or gpg's default key).
set -eu

PPA=${PPA:-ppa:j-georkas/deskmeter}
SERIES=${SERIES:-"noble resolute"}
REV=${REV:-1}
KEY=${DEBSIGN_KEY:-}

cd "$(dirname "$0")/.."
if [ -n "$(git status --porcelain)" ]; then
    echo "ppa.sh: commit your changes first (the upload is built from HEAD)" >&2
    exit 1
fi
command -v dput >/dev/null || { echo "ppa.sh: install dput first" >&2; exit 1; }

v=$(make -s version)
maint=$(sed -n 's/^ -- \(.*>\)  .*/\1/p' debian/changelog | head -n 1)
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

for s in $SERIES; do
    pv="$v+$s$REV"
    src="$work/$s/deskmeter-$v"
    mkdir -p "$src"
    git archive HEAD | tar -x -C "$src"
    # The PPA keeps native versions (0.2.1+noble1); the Debian archive
    # package uses 3.0 (quilt) with an upstream tarball.
    echo "3.0 (native)" > "$src/debian/source/format"
    {
        printf 'deskmeter (%s) %s; urgency=medium\n\n' "$pv" "$s"
        printf '  * DeskMeter %s for Ubuntu %s.\n\n' "$v" "$s"
        printf ' -- %s  %s\n\n' "$maint" "$(date -R)"
        cat debian/changelog
    } > "$src/debian/changelog"
    (cd "$src" && dpkg-buildpackage -S -d ${KEY:+--sign-key="$KEY"})
    dput "$PPA" "$work/$s/deskmeter_${pv}_source.changes"
done
