.DEFAULT_GOAL := help

UV ?= uv
UV_PYTHON ?=
PYTHON ?= python3
PACKAGE ?= datawrapper_mcp
TEST_ARGS ?=
# uv stops with "No environment file found" when UV_ENV_FILE names a file that
# does not exist (common in a fresh worktree). Skip dotenv loading only when the
# file uv would read is missing; a file that exists is always used.
ENV_FILE := $(or $(UV_ENV_FILE),.env)
# Escape spaces so wildcard treats a path with spaces as one filename.
EMPTY :=
SPACE := $(EMPTY) $(EMPTY)
ENV_FILE_ESCAPED := $(subst $(SPACE),\$(SPACE),$(ENV_FILE))
RUN = $(if $(UV_PYTHON),UV_PYTHON=$(UV_PYTHON)) $(UV) run $(if $(wildcard $(ENV_FILE_ESCAPED)),,--no-env-file)
# Also installs the documentation tools.
RUN_DOCS = $(RUN) --group docs

.PHONY: all help bootstrap prune-worktrees run run-with-secrets live-test benchmark try install install-all install-dev install-test install-docs docs docs-check linkcheck build-docs serve-docs check verify diff-check lint format-check format fix type-check dependency-check dead-code-check workflow-check suppression-check manifest-check test test-serial test-parallel coverage mcp-apps-host browser-test build package-check package-verify desktop-extension docker-image docker-clean version-check release-prepare release-publish update-schema-snapshot hooks clean

help: ## Show available commands
	@awk 'BEGIN {FS = ":.*## "}; /^[a-zA-Z0-9_-]+:.*## / {printf "%-18s %s\n", $$1, $$2}' $(MAKEFILE_LIST)

bootstrap: ## Prepare this checkout and install locked dependencies
	$(PYTHON) scripts/worktree_bootstrap.py --uv "$(UV)"

prune-worktrees: ## List finished worktrees that are safe to remove (ARGS=--apply removes them)
	$(PYTHON) scripts/worktree_prune.py $(ARGS)

run: ## Run any command in the project environment, for example: make run ARGS="pytest -x"
	$(RUN) $(ARGS)

run-with-secrets: ## Run a command with your 1Password token, for example: make run-with-secrets ARGS="datawrapper-mcp"
	@UV="$(UV)" scripts/run-with-secrets.sh $(ARGS)

live-test: ## Create and delete one chart of every type in your real Datawrapper account
	@UV="$(UV)" scripts/run-with-secrets.sh pytest -m live tests/live

try: ## Give a real model one prompt, for example: make try ARGS='"make a pie chart"' (uses your accounts)
	@UV="$(UV)" scripts/run-with-secrets.sh python -m benchmarks try $(ARGS)

benchmark: ## Compare the charts AI models make, for example: make benchmark ARGS="run --model sonnet" (uses your accounts)
	$(RUN) python -m benchmarks $(ARGS)

install: install-all ## Install all development dependencies

install-all: ## Install every optional dependency group
	$(UV) sync --all-groups --locked

install-dev: ## Install dependencies for static checks
	$(UV) sync --group dev --locked

install-test: ## Install dependencies for tests
	$(UV) sync --group test --locked $(if $(UV_PYTHON),--python $(UV_PYTHON))

install-docs: ## Install dependencies for documentation
	$(UV) sync --group docs --locked $(if $(UV_PYTHON),--python $(UV_PYTHON))

all: verify ## Run the complete verification suite

check: diff-check lint format-check type-check dependency-check dead-code-check workflow-check suppression-check version-check ## Run fast, non-mutating code checks

verify: check test manifest-check build docs-check ## Run all local CI checks

diff-check: ## Check the diff for whitespace errors
	git diff --check

lint: ## Check code with Ruff
	$(RUN) ruff check

format-check: ## Check formatting with Ruff
	$(RUN) ruff format --check

format: ## Format code with Ruff
	$(RUN) ruff format

fix: ## Apply Ruff lint fixes and formatting
	$(RUN) ruff check --fix
	$(RUN) ruff format

type-check: ## Check static types with ty
	$(RUN) ty check

dependency-check: ## Check dependency declarations with Deptry
	$(RUN) deptry .

dead-code-check: ## Look for unused code with Vulture
	$(RUN) vulture datawrapper_mcp deployment

workflow-check: ## Audit GitHub Actions workflows with Zizmor
	$(RUN) zizmor .github/workflows

suppression-check: ## Fail if lint or type-check suppressions grew past the baseline
	$(RUN) python scripts/check_suppression_inventory.py

version-check: ## Check that every version number matches
	$(RUN) python -m scripts.release check

release-prepare: ## Open a pull request for a release, for example: make release-prepare VERSION=0.5.0
	@test -n "$(VERSION)" || { echo "Say which version, such as VERSION=0.5.0"; exit 2; }
	$(RUN) python -m scripts.release prepare "$(VERSION)"

release-publish: ## Publish the version on main, after checking that it is ready
	$(RUN) python -m scripts.release publish $(ARGS)

manifest-check: ## Check source distribution contents
	$(RUN) check-manifest

test: ## Run tests serially
	$(RUN) pytest $(TEST_ARGS)

test-serial: test ## Run tests without parallel workers

test-parallel: ## Run independent tests with parallel workers
	$(RUN) pytest -n auto $(TEST_ARGS)

coverage: ## Enforce the minimum coverage set in pyproject.toml
	@test -n "$(PACKAGE)" || { echo "Set PACKAGE to the library import name."; exit 2; }
	$(RUN) pytest $(TEST_ARGS) --cov="$(PACKAGE)" --cov-branch --cov-report=term-missing:skip-covered

mcp-apps-host: ## Fetch and build the MCP Apps host used by the browser test
	scripts/build_mcp_apps_host.sh

browser-test: mcp-apps-host ## Check the chart preview renders in a real browser
	$(RUN) --group test --group browser playwright install chromium
	$(RUN) --group test --group browser pytest tests/browser -m browser $(TEST_ARGS)

build: ## Build source and wheel distributions
	rm -rf dist
	$(UV) build --sdist --wheel
	$(RUN) twine check dist/*

package-check: ## Build, install, and import PACKAGE in an isolated environment
	@test -n "$(PACKAGE)" || { echo "Set PACKAGE to the library import name."; exit 2; }
	@temp_dir=$$(mktemp -d); trap 'rm -rf "$$temp_dir"' EXIT; \
	$(UV) build --wheel --out-dir "$$temp_dir/dist"; \
	$(RUN) check-wheel-contents "$$temp_dir"/dist/*.whl; \
	$(UV) venv --no-project "$$temp_dir/venv"; \
	$(UV) pip install --python "$$temp_dir/venv/bin/python" "$$temp_dir"/dist/*.whl; \
	cd "$$temp_dir" && "$$temp_dir/venv/bin/python" -c 'import importlib; importlib.import_module("$(PACKAGE)")'

package-verify: package-check coverage ## Run package import and coverage checks

desktop-extension: ## Build the Claude Desktop extension (needs Node.js)
	UV="$(UV)" scripts/build_desktop_extension.sh

docker-image: ## Build and save the Docker image as a tarball
	docker build -t datawrapper-mcp --platform linux/amd64 --build-arg VERSION="$(VERSION)" --file Dockerfile .
	docker save -o datawrapper-mcp.tar datawrapper-mcp:latest

docker-clean: ## Remove the saved Docker image tarball
	rm -f datawrapper-mcp.tar

update-schema-snapshot: ## Regenerate the golden MCP tool/resource schema snapshot
	$(RUN) python scripts/update_schema_snapshot.py

docs: ## Build HTML documentation
	$(RUN_DOCS) sphinx-build -M html docs docs/_build

docs-check: ## Build documentation and fail on warnings
	$(RUN_DOCS) sphinx-build -M html docs docs/_build -W --keep-going -E

linkcheck: ## Check documentation links and fail on warnings
	$(RUN_DOCS) sphinx-build -M linkcheck docs docs/_build -W --keep-going

build-docs: docs ## Build HTML documentation

serve-docs: ## Serve documentation with live reload
	$(RUN_DOCS) sphinx-autobuild -b html docs docs/_build/html

hooks: ## Run all pre-commit hooks (may modify files)
	$(RUN) pre-commit run --all-files

clean: docker-clean ## Remove generated files and caches
	rm -rf build dist docs/_build .coverage htmlcov .pytest_cache .ruff_cache .ty
	find . -maxdepth 1 -type d -name "*.egg-info" -prune -exec rm -rf {} +
	find . -path ./.venv -prune -o -type d -name __pycache__ -prune -exec rm -rf {} +
