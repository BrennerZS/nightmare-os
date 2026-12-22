# NIGHTMARE OS - common tasks. See docs/BUILD.md and docs/TESTING.md.
PY ?= python3

.PHONY: test test-fast lint branding assemble iso clean independence

test:            ## full test suite (includes the slow QEMU renders when qemu is installed)
	$(PY) -m pytest tests -q

test-fast:       ## everything except the QEMU tests
	$(PY) -m pytest tests -q -m "not qemu"

lint:            ## shellcheck + bash -n on every script
	bash scripts/lint.sh

independence:    ## guard against reuse of another project's files
	bash scripts/check-independence.sh

branding:        ## regenerate branding/dist from branding/src
	$(PY) branding/src/generate.py

assemble:        ## write the archiso profile to build/work/profile (no root, no network)
	$(PY) -I scripts/nm.py assemble --out build/work/profile

iso:             ## real build: Arch host with archiso + BlackArch, root required
	bash scripts/build.sh

clean:
	rm -rf build
