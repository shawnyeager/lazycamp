BLOOD ?= $(shell command -v blood 2>/dev/null || echo $(HOME)/.blood/bin/blood)

.PHONY: all setup check lint test omarchy cosmo verify flows clean

all: omarchy cosmo

setup:
	./scripts/setup-toolchains.sh

check:
	$(BLOOD) check

lint:
	$(BLOOD) lint

test:
	$(BLOOD) test

omarchy:
	./scripts/build-omarchy.sh

cosmo:
	./scripts/build-cosmo.sh

flows:
	./scripts/test-tui-flows.py

verify:
	./scripts/verify-all.sh

clean:
	rm -rf dist build target
