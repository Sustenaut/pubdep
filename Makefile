include pubrules-python.mk

LEAN_VERSION := 4.36.0
LEAN_SHA256 := 2b7ab1ed8b92d2e6abfaf41344823b510064dbc9c0260cac73eb496ab2dea6eb
LEAN_HOME ?= $(CURDIR)/proofs/.lean/lean-$(LEAN_VERSION)-linux

.PHONY: check classes proofs

check: sync-check rules ## Everything CI runs

classes: $(LEAN_HOME)/bin/lean ## Write the Python and vectors that proofs/*.lean print
	$(LEAN_HOME)/bin/lean --run proofs/Classes.lean > src/pubdep/classes.py
	$(LEAN_HOME)/bin/lean --run proofs/Classes.lean cases > tests/vectors/classes.json
	$(LEAN_HOME)/bin/lean --run proofs/Waits.lean > src/pubdep/waits.py
	$(LEAN_HOME)/bin/lean --run proofs/Waits.lean cases > tests/vectors/waits.json

proofs: $(LEAN_HOME)/bin/lean ## Check the Lean proofs, and that the Python is what they print
	cd proofs && PATH="$(LEAN_HOME)/bin:$$PATH" ../.venv/bin/python -m pytest -q $(PYTEST_ARGS)

$(LEAN_HOME)/bin/lean:
	mkdir -p proofs/.lean
	curl -fsSL --retry 3 -o proofs/.lean/lean.tar.zst https://github.com/leanprover/lean4/releases/download/v$(LEAN_VERSION)/lean-$(LEAN_VERSION)-linux.tar.zst
	echo "$(LEAN_SHA256)  proofs/.lean/lean.tar.zst" | sha256sum -c -
	tar --zstd -xf proofs/.lean/lean.tar.zst -C proofs/.lean
	rm proofs/.lean/lean.tar.zst
