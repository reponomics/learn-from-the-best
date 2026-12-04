PYTHON_BOOTSTRAP ?= python3
PYTHON ?= venv/bin/python
SNAPSHOT ?= $(SNAPSHOT_DIR)/projects.json
DATABASE ?= data/search.sqlite
REPORT ?= benchmarks/local.json
PORT ?= 8765
PIP ?= $(PYTHON) -m pip
RUFF ?= $(PYTHON) -m ruff
MYPY ?= $(PYTHON) -m mypy
COVERAGE ?= $(PYTHON) -m coverage
ACTIONLINT ?= actionlint
FUZZ_TARGET ?= project_conditions
FUZZ_SECONDS ?= 60
FUZZ_OUTPUT ?= output/fuzz/$(FUZZ_TARGET)
NPM ?= npm
DOCKER ?= docker
FLY ?= fly
IMAGE ?= best-practices-data:local
APP ?=
BASE_URL ?= http://127.0.0.1:8080
ORIGIN_URL ?=
CLIENTS ?= 1
ROUNDS ?= 2
HTTP_REPORT ?= benchmarks/http.json
PROJECT_REPORT ?= benchmarks/project-queries.json
TRACK_REPORT ?= benchmarks/tracks.json
SNAPSHOT_DIR ?= data/raw/daily
REFRESH_REPORT ?= data/refresh-report.json
COUNT_REPORT ?= $(dir $(SNAPSHOT))count-check.json
FORCE_REBUILD ?= false
CONTAINER_NAME ?= best-practices-data-check
REGISTRY_IMAGE ?=
CATALOG_REVISION ?=
HURDLE_REPORT_DIR ?= output/research/hurdles
MISSING_URL_REPORT_DIR ?= output/research/missing-urls
FINDINGS_CATALOG_DIR ?= findings/catalog
HURDLE_CATALOG_DIR ?= $(FINDINGS_CATALOG_DIR)
FINDINGS_BUNDLE ?= $(HURDLE_REPORT_DIR)/hurdles.json
LANGUAGE_FINDINGS_BUNDLE ?= $(LANGUAGE_REPORT_DIR)/languages.json
LANGUAGE_REPORT_DIR ?= output/research/languages
FINDINGS_DIR ?= analysis/published
FINDING_REPORT_DIR ?= output/research
AGGREGATE_ONLY ?= false
FINDING_EXPORT_FLAGS = $(if $(filter true,$(AGGREGATE_ONLY)),--aggregate-only,)

.PHONY: frontend-install frontend-build frontend-test frontend-dev help setup build index-criteria index-projects index-tiered index-dates index-statuses index-tracks index-languages benchmark benchmark-projects benchmark-tracks benchmark-http test serve setup-service service container-build container-run deploy
.DEFAULT_GOAL := help
.PHONY: fetch check-count refresh refresh-index refresh-key smoke container-check deploy-image setup-catalog catalog-refresh catalog-check
.PHONY: setup-python-dev setup-dev check lint typecheck coverage python-check python-lint python-typecheck python-typecheck-strict python-coverage frontend-check frontend-lint frontend-typecheck
.PHONY: research-hurdles research-test findings-publish research-languages findings-refresh finding-requirements finding-languages finding-mappings finding-coupling finding-mentions
.PHONY: workflow-lint setup-fuzz fuzz

help: ## List available targets
	@awk 'BEGIN {FS = ":.*## "} /^[a-zA-Z_-]+:.*## / {printf "%-14s %s\n", $$1, $$2}' $(MAKEFILE_LIST)

setup: ## Create a standard-library-only Python environment
	$(PYTHON_BOOTSTRAP) -m venv venv

setup-catalog: setup ## Install the pinned criterion catalog generator dependency
	$(PIP) install --require-hashes -r requirements-catalog.txt
	$(PIP) check

setup-python-dev: setup ## Install pinned Python quality tools and verify dependency consistency
	$(PIP) install --require-hashes -r requirements-dev.txt
	$(PIP) check

setup-fuzz: setup ## Install the pinned Linux x86-64 fuzzing dependency
	$(PIP) install --only-binary=:all: --require-hashes -r requirements-fuzz.txt
	$(PIP) check

fuzz: ## Fuzz FUZZ_TARGET for FUZZ_SECONDS, retaining corpus and crash inputs under FUZZ_OUTPUT
	@case "$(FUZZ_TARGET)" in project_conditions|origin_auth) ;; *) echo 'Unknown FUZZ_TARGET'; exit 2;; esac
	mkdir -p "$(FUZZ_OUTPUT)/corpus" "$(FUZZ_OUTPUT)/crashes"
	cp fuzz/corpus/$(FUZZ_TARGET)/* "$(FUZZ_OUTPUT)/corpus/"
	@status=0; $(PYTHON) "fuzz/fuzz_$(FUZZ_TARGET).py" "$(FUZZ_OUTPUT)/corpus" \
		-max_total_time=$(FUZZ_SECONDS) -timeout=10 -max_len=4096 -rss_limit_mb=1024 \
		-artifact_prefix="$(FUZZ_OUTPUT)/crashes/" >"$(FUZZ_OUTPUT)/run.log" 2>&1 || status=$$?; \
	cat "$(FUZZ_OUTPUT)/run.log"; exit $$status

workflow-lint: ## Validate GitHub Actions workflow syntax and expressions
	$(ACTIONLINT) .github/workflows/*.yml

setup-dev: setup-python-dev frontend-install ## Install the Python and frontend development environments
	$(MAKE) catalog-refresh

check: python-check frontend-check ## Run the same Python and TypeScript quality gates as CI

lint: python-lint frontend-lint ## Lint Python, Vue and TypeScript

typecheck: python-typecheck frontend-typecheck ## Run mypy and strict Vue/TypeScript checking

coverage: python-coverage frontend-test ## Test both languages and enforce their measured coverage floors

python-check: python-lint python-typecheck python-coverage ## Run Python lint, types, tests and coverage

python-lint: ## Check Python correctness and imports with Ruff
	$(RUFF) check scripts tests findings fuzz

python-typecheck: ## Check every Python application module with the configured mypy policy
	$(MYPY)

python-typecheck-strict: ## Assess remaining strict mypy debt (diagnostic; may fail)
	$(MYPY) --strict

python-coverage: catalog-check frontend-build ## Run Python tests with branch coverage and retain reports before enforcing the floor
	@set -eu; status=0; \
	$(COVERAGE) erase; \
	$(COVERAGE) run -m unittest discover -s tests -v || status=$$?; \
	$(COVERAGE) xml --fail-under=0; \
	$(COVERAGE) json --fail-under=0; \
	$(COVERAGE) html --fail-under=0; \
	$(COVERAGE) report || status=$$?; \
	exit $$status

build: catalog-check ## Stream the snapshot into SQLite and build a trigram index
	$(PYTHON) scripts/build_index.py --snapshot "$(SNAPSHOT)" --database "$(DATABASE)"

fetch: ## Download projects into a new SNAPSHOT_DIR and reconcile the public count
	$(PYTHON) scripts/download_projects.py "$(SNAPSHOT_DIR)"
	$(MAKE) check-count SNAPSHOT="$(SNAPSHOT_DIR)/projects.json"

check-count: ## Compare an existing export with the public count and reconcile feed drift
	$(PYTHON) scripts/check_project_count.py --snapshot "$(SNAPSHOT)" --report "$(COUNT_REPORT)"

catalog-refresh: ## Fetch production criterion wording and generate the deployment catalog
	$(PYTHON) scripts/refresh_catalog.py $(if $(CATALOG_REVISION),--revision "$(CATALOG_REVISION)",)

catalog-check: ## Validate the generated catalog offline (run catalog-refresh if missing)
	@$(PYTHON) scripts/refresh_catalog.py --check >/dev/null

refresh: catalog-refresh ## Refresh criteria, then validate or rebuild indexes from a completed acquisition
	$(MAKE) refresh-index

refresh-index: catalog-check ## Validate or rebuild search indexes without changing Findings
	$(PYTHON) scripts/refresh_data.py --snapshot "$(SNAPSHOT)" --database "$(DATABASE)" --report "$(REFRESH_REPORT)" $(if $(filter true,$(FORCE_REBUILD)),--force,)

refresh-key: catalog-check ## Print the cache identity of the acquired data, catalog and current indexer
	@$(PYTHON) scripts/refresh_data.py --snapshot "$(SNAPSHOT)" --print-cache-key

index-criteria: ## Add the criterion lookup index to an existing prototype database
	$(PYTHON) -c 'import sqlite3, sys; from pathlib import Path; c = sqlite3.connect(Path(sys.argv[1]).resolve().as_uri() + "?mode=rw", uri=True); c.execute("CREATE INDEX IF NOT EXISTS justifications_criterion ON justifications(criterion, id)"); c.commit(); c.close()' "$(DATABASE)"

index-projects: ## Add project lookup and recorded criterion statuses from the snapshot
	$(PYTHON) scripts/index_project_details.py --database "$(DATABASE)" --snapshot "$(SNAPSHOT)"

index-tiered: ## Add project tiered percentages from the matching snapshot
	$(PYTHON) scripts/index_tiered.py --database "$(DATABASE)" --snapshot "$(SNAPSHOT)"

index-dates: ## Add assessment record creation and update dates from the matching snapshot
	$(PYTHON) scripts/index_dates.py --database "$(DATABASE)" --snapshot "$(SNAPSHOT)"

index-tracks: ## Add Baseline progress and participation from the matching snapshot
	$(PYTHON) scripts/index_tracks.py --database "$(DATABASE)" --snapshot "$(SNAPSHOT)"

index-languages: ## Index recorded BadgeApp languages from the matching snapshot
	$(PYTHON) scripts/index_languages.py --database "$(DATABASE)" --snapshot "$(SNAPSHOT)"

index-statuses: ## Index every recorded criterion status for cross-criterion project queries
	$(PYTHON) scripts/index_statuses.py --database "$(DATABASE)"

benchmark: ## Measure scans, indexed searches and counts
	$(PYTHON) scripts/benchmark.py --database "$(DATABASE)" --output "$(REPORT)"

benchmark-projects: ## Measure warm cross-criterion project searches and counts
	$(PYTHON) scripts/benchmark_projects.py --database "$(DATABASE)" --output "$(PROJECT_REPORT)"

benchmark-tracks: ## Measure warm track-filtered searches and counts
	$(PYTHON) scripts/benchmark_tracks.py --database "$(DATABASE)" --output "$(TRACK_REPORT)"

research-hurdles: ## Reproduce Metal hurdle rankings from SNAPSHOT with pinned scoring rules
	$(PYTHON) scripts/analyze_hurdles.py --snapshot "$(SNAPSHOT)" --catalog-dir "$(HURDLE_CATALOG_DIR)" --output-dir "$(HURDLE_REPORT_DIR)"

.PHONY: research-missing-urls
research-missing-urls: ## Find Met explanations missing required URLs across Metal levels, without response text
	$(PYTHON) scripts/analyze_missing_urls.py --snapshot "$(SNAPSHOT)" --catalog-dir "$(FINDINGS_CATALOG_DIR)" --output-dir "$(MISSING_URL_REPORT_DIR)"

.PHONY: finding-missing-urls
finding-missing-urls: ## Generate aggregate-only missing-URL findings for public reporting
	$(PYTHON) findings/missing-urls/run.py --snapshot "$(SNAPSHOT)" --catalog-dir "$(FINDINGS_CATALOG_DIR)" --output-dir "$(FINDING_REPORT_DIR)/missing-urls"

research-languages: ## Reproduce language rankings, evidence, CSV and summary from SNAPSHOT
	$(PYTHON) scripts/analyze_languages.py --snapshot "$(SNAPSHOT)" --output "$(LANGUAGE_FINDINGS_BUNDLE)" --report-dir "$(LANGUAGE_REPORT_DIR)"

finding-requirements: ## Run the requirements study independently without changing published Findings
	$(PYTHON) findings/requirements/run.py --snapshot "$(SNAPSHOT)" --catalog-dir "$(FINDINGS_CATALOG_DIR)" --output-dir "$(FINDING_REPORT_DIR)/requirements" $(FINDING_EXPORT_FLAGS)

finding-languages: ## Run the language study independently without changing published Findings
	$(PYTHON) findings/languages/run.py --snapshot "$(SNAPSHOT)" --catalog-dir "$(FINDINGS_CATALOG_DIR)" --output-dir "$(FINDING_REPORT_DIR)/languages" $(FINDING_EXPORT_FLAGS)

finding-mappings: ## Run the mapped-criteria study independently without changing published Findings
	$(PYTHON) findings/mappings/run.py --snapshot "$(SNAPSHOT)" --catalog-dir "$(FINDINGS_CATALOG_DIR)" --output-dir "$(FINDING_REPORT_DIR)/mappings" $(FINDING_EXPORT_FLAGS)

finding-coupling: ## Run criterion coupling independently without changing published Findings
	$(PYTHON) findings/coupling/run.py --snapshot "$(SNAPSHOT)" --catalog-dir "$(FINDINGS_CATALOG_DIR)" --output-dir "$(FINDING_REPORT_DIR)/coupling" $(FINDING_EXPORT_FLAGS)

finding-mentions: ## Run project mention rankings independently without changing published Findings
	$(PYTHON) findings/mentions/run.py --snapshot "$(SNAPSHOT)" --catalog-dir "$(FINDINGS_CATALOG_DIR)" --output-dir "$(FINDING_REPORT_DIR)/mentions" $(FINDING_EXPORT_FLAGS)

.PHONY: findings-restore
findings-restore: ## Copy the deployed Findings into a fresh publication directory for a search-only deployment
	$(PYTHON) scripts/restore_findings.py --app "$(APP)" --published-dir "$(FINDINGS_DIR)" --fly "$(FLY)" --docker "$(DOCKER)"

findings-refresh: ## Run all studies and atomically refresh the UI's Findings generation
	$(PYTHON) scripts/refresh_findings.py --snapshot "$(SNAPSHOT)" --catalog-dir "$(FINDINGS_CATALOG_DIR)" --published-dir "$(FINDINGS_DIR)"

research-test: ## Verify research scoring rules, cohorts and deterministic artifacts
	$(PYTHON) -m unittest discover -s tests -p 'test_aggregate_outputs.py' -v
	$(PYTHON) -m unittest discover -s tests -p 'test_analyze_hurdles.py' -v
	$(PYTHON) -m unittest discover -s tests -p 'test_language_findings.py' -v
	$(PYTHON) -m unittest discover -s tests -p 'test_mapping_findings.py' -v
	$(PYTHON) -m unittest discover -s tests -p 'test_refresh_findings.py' -v
	$(PYTHON) -m unittest discover -s tests -p 'test_coupling_findings.py' -v
	$(PYTHON) -m unittest discover -s tests -p 'test_mention_findings.py' -v
	$(PYTHON) -m unittest discover -s tests -p 'test_analyze_missing_urls.py' -v
	$(PYTHON) -m unittest discover -s tests -p 'test_missing_url_findings.py' -v

findings-publish: ## Package one requirements analysis without changing the UI's selected generation
	$(PYTHON) scripts/publish_findings.py --results "$(HURDLE_REPORT_DIR)/results.json" --snapshot "$(SNAPSHOT)" --output "$(FINDINGS_BUNDLE)"

benchmark-http: ## Run a finite HTTP workload against a service you control
	$(PYTHON) scripts/benchmark_http.py --base-url "$(BASE_URL)" --clients "$(CLIENTS)" --rounds "$(ROUNDS)" --output "$(HTTP_REPORT)"

frontend-install: ## Install the locked frontend dependencies (Node 24)
	$(NPM) ci

frontend-check: frontend-lint frontend-typecheck frontend-test frontend-build ## Run Vue/TypeScript lint, types, coverage and the production build

frontend-lint: ## Lint Vue and TypeScript with ESLint
	$(NPM) run lint

frontend-typecheck: ## Check Vue, TypeScript tests and build configuration without emitting files
	$(NPM) run typecheck

frontend-build: ## Type-check and compile the browser application
	$(NPM) run build

frontend-test: ## Test the frontend and enforce its coverage thresholds
	$(NPM) run test:coverage

frontend-dev: ## Run Vite with live reload; start the Python API separately
	$(NPM) run dev

test: catalog-check frontend-build ## Verify literal matching, Unicode semantics and cursor pagination
	$(PYTHON) -m unittest discover -s tests -v

serve: catalog-check frontend-build ## Open the local search prototype at http://127.0.0.1:8765
	$(PYTHON) scripts/serve.py --database "$(DATABASE)" --port "$(PORT)"

setup-service: ## Install the pinned hosted HTTP server into venv
	$(PIP) install -r requirements-service.txt

service: catalog-check frontend-build ## Serve through Waitress (local port; listens on all interfaces)
	DATABASE="$(DATABASE)" PORT="$(PORT)" $(PYTHON) scripts/service.py

container-build: catalog-check ## Build the Linux amd64 deployment image with the search snapshot and catalog
	$(DOCKER) build --platform linux/amd64 -t "$(IMAGE)" .

container-run: ## Test a read-only container with 512 MiB RAM and one CPU
	$(DOCKER) run --rm --platform linux/amd64 --name best-practices-data-check --read-only --tmpfs /tmp:size=16m --memory=512m --memory-swap=512m --cpus=1 -p 127.0.0.1:8080:8080 "$(IMAGE)"

smoke: ## Verify HTTP assets, dataset, Findings generation and search against local artifacts
	$(PYTHON) scripts/smoke_service.py --base-url "$(BASE_URL)" --database "$(DATABASE)" $(if $(ORIGIN_URL),--origin-url "$(ORIGIN_URL)",)

container-check: ## Start the built image, smoke-test it, then remove the test container
	@set -eu; \
	$(DOCKER) run -d --platform linux/amd64 --name "$(CONTAINER_NAME)" --read-only --tmpfs /tmp:size=16m --memory=512m --memory-swap=512m --cpus=1 -p 127.0.0.1:8080:8080 "$(IMAGE)"; \
	trap '$(DOCKER) logs "$(CONTAINER_NAME)"; $(DOCKER) rm -f "$(CONTAINER_NAME)"' EXIT; \
	$(MAKE) smoke BASE_URL=http://127.0.0.1:8080

deploy: ## Deploy the application to an existing Fly app: make deploy APP=name
	@test -n "$(APP)" || (echo 'Set APP to the dedicated Fly application name.'; exit 1)
	$(FLY) deploy --app "$(APP)" --local-only --ha=true

deploy-image: ## Push and deploy the already-tested IMAGE to an existing Fly APP
	@test -n "$(APP)" -a -n "$(REGISTRY_IMAGE)" || (echo 'Set APP and REGISTRY_IMAGE.'; exit 1)
	$(FLY) auth docker
	$(DOCKER) tag "$(IMAGE)" "$(REGISTRY_IMAGE)"
	$(DOCKER) push "$(REGISTRY_IMAGE)"
	$(FLY) deploy --app "$(APP)" --image "$(REGISTRY_IMAGE)" --ha=true --yes --wait-timeout 5m

.PHONY: index-catalog
index-catalog: catalog-check ## Transactionally update relational criterion definitions and categories
	$(PYTHON) scripts/criterion_catalog.py --database "$(DATABASE)"
