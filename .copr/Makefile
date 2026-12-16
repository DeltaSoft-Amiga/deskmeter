# COPR "make srpm" build: builds the source RPM from this git checkout.
# COPR runs: make -f .copr/Makefile srpm outdir=<dir> [spec=<path>]

spec   ?= packaging/rpm/deskmeter.spec
outdir ?= $(CURDIR)/srpm

srpm:
	dnf -y install git make rpm-build
	git config --global --add safe.directory '*'
	mkdir -p $(outdir)
	v=$$(make -s version) && \
	git archive --format=tar.gz --prefix=deskmeter-$$v/ \
		-o $(outdir)/deskmeter-$$v.tar.gz HEAD
	rpmbuild -bs $(spec) \
		--define "_sourcedir $(outdir)" \
		--define "_srcrpmdir $(outdir)"

.PHONY: srpm
