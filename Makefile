# The suite runs traced (src/pubdep/trace.py), which `make links` reads. The
# core is the one that tells each test's lines apart, on every Python.
PYTEST_ARGS = -n auto -p pubdep.trace
export COVERAGE_CORE = ctrace

include pubrules-python.mk

.PHONY: check links retest

check: sync-check functional ## Everything CI runs

links: functional ## Run the suite and link each function to the tests that ran it
	.venv/bin/pubdep links

retest: ## Run the tests linked to what changed since `make links`
	.venv/bin/pubdep tests
	.venv/bin/pubdep tests --args > coverage/tests.args
	if [ -s coverage/tests.args ]; then cd tests && ../.venv/bin/python -m pytest -q -n auto @../coverage/tests.args; fi
