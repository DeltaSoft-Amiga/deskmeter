# DeskMeter: install for distribution packages.
#   make install PREFIX=/usr DESTDIR=$pkgdir
#   make uninstall PREFIX=/usr/local
# For a quick per-user install use ./install.sh instead.

APP      = deskmeter
APPID    = io.github.DeltaSoft_Amiga.deskmeter
VERSION := $(shell sed -n 's/^__version__ = "\(.*\)"/\1/p' src/$(APP)/__init__.py)

PREFIX  ?= /usr/local
BINDIR  ?= $(PREFIX)/bin
DATADIR ?= $(PREFIX)/share
PKGDIR  ?= $(DATADIR)/$(APP)
MANDIR  ?= $(DATADIR)/man
PYTHON  ?= python3
INSTALL ?= install

all:
	@echo "Nothing to build. Run 'make install' (PREFIX=$(PREFIX))."

install:
	$(INSTALL) -d $(DESTDIR)$(PKGDIR)/$(APP)
	$(INSTALL) -m 644 src/$(APP)/*.py $(DESTDIR)$(PKGDIR)/$(APP)/
	$(INSTALL) -d $(DESTDIR)$(BINDIR)
	printf '#!/bin/sh\nPYTHONPATH="%s$${PYTHONPATH:+:$$PYTHONPATH}" exec %s -m %s "$$@"\n' \
		'$(PKGDIR)' '$(PYTHON)' '$(APP)' > $(DESTDIR)$(BINDIR)/$(APP)
	chmod 755 $(DESTDIR)$(BINDIR)/$(APP)
	$(INSTALL) -Dm 644 data/$(APP).desktop $(DESTDIR)$(DATADIR)/applications/$(APP).desktop
	$(INSTALL) -Dm 644 data/$(APP).svg $(DESTDIR)$(DATADIR)/icons/hicolor/scalable/apps/$(APP).svg
	$(INSTALL) -Dm 644 data/$(APPID).metainfo.xml $(DESTDIR)$(DATADIR)/metainfo/$(APPID).metainfo.xml
	$(INSTALL) -Dm 644 data/$(APP).1 $(DESTDIR)$(MANDIR)/man1/$(APP).1

uninstall:
	rm -rf $(DESTDIR)$(PKGDIR)
	rm -f $(DESTDIR)$(BINDIR)/$(APP) \
	      $(DESTDIR)$(DATADIR)/applications/$(APP).desktop \
	      $(DESTDIR)$(DATADIR)/icons/hicolor/scalable/apps/$(APP).svg \
	      $(DESTDIR)$(DATADIR)/metainfo/$(APPID).metainfo.xml \
	      $(DESTDIR)$(MANDIR)/man1/$(APP).1

# Static checks (no display needed).
lint:
	$(PYTHON) -m compileall -q src
	desktop-file-validate data/$(APP).desktop
	appstreamcli validate --no-net data/$(APPID).metainfo.xml

# Source tarball: deskmeter-VERSION.tar.gz (from the committed tree).
dist:
	git archive --format=tar.gz --prefix=$(APP)-$(VERSION)/ -o $(APP)-$(VERSION).tar.gz HEAD

version:
	@echo $(VERSION)

# Upload the source package to the Launchpad PPA (see packaging/ppa.sh).
ppa:
	packaging/ppa.sh

.PHONY: all install uninstall lint dist version ppa
