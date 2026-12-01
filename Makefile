PREFIX ?= /usr/local
DESTDIR ?=
BINDIR ?= $(PREFIX)/bin
PKGLIBDIR ?= $(PREFIX)/lib/vmkit
DOCDIR ?= $(PREFIX)/share/doc/vmkit
LICENSEDIR ?= $(PREFIX)/share/licenses/vmkit
DISTDIR ?= dist
PYTHON ?= python3

VERSION := $(shell cat VERSION)
COMMANDS := vmkit vmkit-check vmkit-record vmkit-report
MODULES := $(wildcard lib/vmkit/*.py)

.PHONY: all check install uninstall dist

all:

check:
	$(PYTHON) -m unittest

install:
	install -d '$(DESTDIR)$(PKGLIBDIR)/bin' '$(DESTDIR)$(PKGLIBDIR)/lib/vmkit' '$(DESTDIR)$(BINDIR)'
	install -m 644 VERSION '$(DESTDIR)$(PKGLIBDIR)/VERSION'
	install -m 644 $(MODULES) '$(DESTDIR)$(PKGLIBDIR)/lib/vmkit/'
	rel="$$(realpath -m -s --relative-to='$(BINDIR)' '$(PKGLIBDIR)/bin')" && \
	for c in $(COMMANDS); do \
		install -m 755 "bin/$$c" '$(DESTDIR)$(PKGLIBDIR)/bin/'"$$c" && \
		{ [ "$$rel" = . ] || ln -sfn "$$rel/$$c" '$(DESTDIR)$(BINDIR)/'"$$c"; } || exit 1; \
	done
	install -Dm 644 README.md '$(DESTDIR)$(DOCDIR)/README.md'
	install -Dm 644 LICENSE '$(DESTDIR)$(LICENSEDIR)/LICENSE'

uninstall:
	for c in $(COMMANDS); do rm -f '$(DESTDIR)$(BINDIR)/'"$$c"; done
	rm -f '$(DESTDIR)$(PKGLIBDIR)/VERSION' '$(DESTDIR)$(PKGLIBDIR)'/bin/* '$(DESTDIR)$(PKGLIBDIR)'/lib/vmkit/*.py
	rm -f '$(DESTDIR)$(DOCDIR)/README.md' '$(DESTDIR)$(LICENSEDIR)/LICENSE'
	-rmdir '$(DESTDIR)$(PKGLIBDIR)/lib/vmkit' '$(DESTDIR)$(PKGLIBDIR)/lib' '$(DESTDIR)$(PKGLIBDIR)/bin' '$(DESTDIR)$(PKGLIBDIR)' '$(DESTDIR)$(DOCDIR)' '$(DESTDIR)$(LICENSEDIR)'

dist:
	@test "$$(git show HEAD:VERSION)" = '$(VERSION)' || { echo "dist: VERSION $(VERSION) is not the committed VERSION; commit it first" >&2; exit 1; }
	install -d '$(DISTDIR)'
	git archive --format=tar.gz --prefix='vmkit-$(VERSION)/' -o '$(DISTDIR)/vmkit-$(VERSION).tar.gz' HEAD
