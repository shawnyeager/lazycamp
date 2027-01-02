BLOOD ?= $(shell command -v blood 2>/dev/null || echo $(HOME)/.blood/bin/blood)

.PHONY: all setup check lint test check-docs omarchy cosmo verify flows test-install screenshots demo-gif clean

all: omarchy cosmo

setup:
	./scripts/setup-toolchains.sh

check:
	$(BLOOD) check

lint:
	$(BLOOD) lint

test:
	$(BLOOD) test

check-docs:
	python3 ./scripts/check-docs.py

omarchy:
	./scripts/build-omarchy.sh

cosmo:
	./scripts/build-cosmo.sh

flows:
	./scripts/test-tui-flows.py

# Depends on the builds because the release tarball carries its own copy of install-omarchy.sh.
test-install: all
	./scripts/test-install.py
	./scripts/test-install-omarchy.py

verify:
	./scripts/verify-all.sh

screenshots: omarchy
	./scripts/capture-screenshots.py

demo-gif: omarchy
	./scripts/capture-demo-gif.py

clean:
	rm -rf dist build target
