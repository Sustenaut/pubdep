# The suite runs traced (pubtest's plugin pubtest.trace), which `make links`
# reads. The core is the one that tells each test's lines apart, on every Python.
PYTEST_ARGS = -n auto -p pubtest.trace
export COVERAGE_CORE = ctrace

include pubrules-python.mk

.PHONY: check links rules retest

check: sync-check rules ## Everything CI runs

links: functional ## Run the suite and link each function to the tests that ran it
	.venv/bin/pubtest links

rules: links ## Hold each rule's id against the run: its scenarios run its item
	.venv/bin/pubdep rules --check

retest: ## Run the tests linked to what changed since `make links`
	.venv/bin/pubtest tests
	.venv/bin/pubtest tests --args > coverage/tests.args
	if [ -s coverage/tests.args ]; then cd tests && ../.venv/bin/python -m pytest -q -n auto @../coverage/tests.args; fi
