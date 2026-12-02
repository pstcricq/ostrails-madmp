.DEFAULT_GOAL := help
.PHONY: help install config lint format pre-commit test-unit test-integration test-coverage test-smoke validate-all validate-rules validate-projects validate-models validate-frozen assess-conformance packages-generate store-migrate store-sync api-serve dsw-admin dsw-publish dsw-submission dsw-sync image-build docker-up docker-down docker-ps docker-logs docker-reset k8s-check k3d-up k3d-down k8s-up k8s-down k8s-ps k8s-logs k8s-reset docs-serve docs-build ci clean
.SILENT:

# Blank line once at the top of the output, then one after each command.
$(info )

# Run a command followed by a blank line and keep its exit code.
# Its argument holds no comma: $(call) splits its arguments on commas.
run = $(1); status=$$?; echo; exit $$status

# A section per group of the madmp command, named after it: `uv run madmp
# --help` lists the commands.

UV  := uv
RUN := $(UV) run

# What `make validate-all` and `validate-frozen` compare this checkout with, a
# branch or a commit, given to madmp as --base; unset, madmp's own default
# (origin/main).
BASE ?=

# What `make assess-conformance` assesses, a DMP file or a directory of them,
# no default.
DMP ?=

# What `make packages-generate` and `dsw-publish` take, a project's directory
# or one of its versions; unset, every version of every project.
PROJECT ?=

# Where `make packages-generate` writes the packages it builds; unset, nowhere.
OUT ?=

# Every shell script of the repository, for shellcheck.
SCRIPTS := find . -name '*.sh' -not -path './.*/*'

# docker compose on this machine: the madmp image built from this checkout
# (compose.dev.yaml). docker compose reads .env itself. With every profile, it
# reaches every container of the stack, whatever STACK_SERVERS is now.
COMPOSE := docker compose -f compose.yaml -f compose.dev.yaml
COMPOSE_ALL := $(COMPOSE) --profile "*"

# The local Kubernetes cluster by its name in kubernetes/k3d.yaml
# (metadata.name), and its context.
CLUSTER := $(shell sed -n 's/^  name: \(..*\)/\1/p' kubernetes/k3d.yaml)
CONTEXT := k3d-$(CLUSTER)
# The Kubernetes version of its k3s image (rancher/k3s:v1.30.10-k3s1 ->
# 1.30.10).
KUBERNETES_VERSION := $(shell sed -n 's|^image: rancher/k3s:v\([0-9.]*\)-k3s.*|\1|p' kubernetes/k3d.yaml)
# The stack's namespace.
NAMESPACE = $(call setting,STACK_NAME)
KUBECTL = kubectl --context $(CONTEXT) -n $(NAMESPACE)

# What `make k3d-up` adds to `k3d cluster create`, its flags over k3d.yaml;
# unset, nothing.
K3D_ARGS ?=

# What `make test-coverage` adds to pytest, its options; unset, nothing.
ARGS ?=

# The address of the DMP API `make test-smoke` reads, the one of docker-up by
# default, http://localhost:8090 for k8s-up.
DMP_API ?= http://localhost:8081

# The image `make image-build` builds, its name and tag.
IMAGE ?= madmp:local

# The file of values the targets below that need some read, when it exists:
# .env, and kubernetes/.env for k8s-*; ENV_FILE=<file> gives another. A
# variable of the environment replaces its own. ENV_FILE= reads the
# environment alone.
ENV_FILE = $(wildcard .env)
k8s-%: ENV_FILE = $(wildcard kubernetes/.env)
RUN_ENV = $(RUN) $(if $(ENV_FILE),--env-file $(ENV_FILE))

# The command that follows WITH_VALUES finds the values in its environment:
# uv adds those of the file, and is not needed without one. $(call setting,NAME)
# is one of them, an error when it is unset or empty.
WITH_VALUES = $(if $(ENV_FILE),$(RUN_ENV))
setting = $(or $($(1)),$(shell $(WITH_VALUES) printenv $(1)),$(error $(1) is not set))

# The chart of the stack on Kubernetes, and its values, read from the
# environment by values.jq and given to helm on stdin.
CHART := kubernetes/chart
VALUES = $(WITH_VALUES) jq -n -f kubernetes/values.jq

help: ## Show this help
	awk 'BEGIN {FS = ":.*##"; printf "Usage: make \033[36m<target>\033[0m\n\n"} \
		/^[a-zA-Z0-9_-]+:.*##/ { printf "  \033[36m%-18s\033[0m %s\n", $$1, $$2 } \
		/^##@/ { printf "\n\033[1m%s\033[0m\n", substr($$0, 5) }' $(MAKEFILE_LIST)
	echo

##@ Environment

install: ## Install the locked environment and the git hooks
	$(call run,$(UV) sync --extra api)
	$(call run,$(RUN) pre-commit install)

##@ Config (madmp config, ENV_FILE=.env)

config: ## Show the settings madmp reads, the secrets masked
	$(call run,$(RUN_ENV) madmp config show)

##@ Quality

lint: ## Lint the Python (ruff) and the shell scripts (shellcheck)
	$(call run,$(RUN) ruff check .)
	$(call run,$(RUN) ruff format --check .)
	$(call run,$(SCRIPTS) -exec $(RUN) shellcheck -x {} + && echo "shellcheck: no issue")

format: ## Format and auto-fix the Python
	$(call run,$(RUN) ruff check --fix .)
	$(call run,$(RUN) ruff format .)

pre-commit: ## Run every pre-commit hook on every file
	$(call run,$(RUN) pre-commit run --all-files --show-diff-on-failure)

##@ Validate (madmp validate)

validate-all: ## Run every validate-* step, stopping at the first failure
	$(call run,$(RUN) madmp validate all $(if $(BASE),--base $(BASE)))

validate-rules: ## Check each rules file: meta-schema, path, coherence
	$(call run,$(RUN) madmp validate rules)

validate-projects: ## Check each project: schema and path
	$(call run,$(RUN) madmp validate projects)

validate-models: ## Resolve each project's pins and merge their rules
	$(call run,$(RUN) madmp validate models)

validate-frozen: ## Check no published version changed (BASE=origin/main)
	$(call run,$(RUN) madmp validate frozen $(if $(BASE),--base $(BASE)))

##@ Assess (madmp assess)

assess-conformance: ## Check DMP=<file or dir> against the rules it pins
	$(if $(DMP),,$(error DMP is not set: make assess-conformance DMP=<file or directory>))
	$(call run,$(RUN) madmp assess conformance $(DMP))

##@ Packages (madmp packages)

packages-generate: ## Build and check every KM and template (OUT=, PROJECT=)
	$(call run,$(RUN) madmp packages generate $(if $(OUT),--out $(OUT)) $(PROJECT))

##@ Store (madmp store, ENV_FILE=.env)

store-migrate: ## Bring the tables to this version's schema
	$(call run,$(RUN_ENV) madmp store migrate)

store-sync: ## Copy the rules and the projects into the database
	$(call run,$(RUN_ENV) madmp store sync)

##@ API (madmp api, ENV_FILE=.env)

api-serve: ## Serve the DMP API on 127.0.0.1:8081, until stopped
	$(RUN_ENV) madmp api serve

##@ DSW (madmp dsw, ENV_FILE=.env)

dsw-admin: ## Make sure of DSW's administrator, DSW_ADMIN_USER
	$(call run,$(RUN_ENV) madmp dsw admin)

dsw-publish: ## Upload what DSW lacks, refuse a changed one (PROJECT=)
	$(call run,$(RUN_ENV) madmp dsw publish $(PROJECT))

dsw-submission: ## Set DSW's submission service for the templates it holds
	$(call run,$(RUN_ENV) madmp dsw submission)

dsw-sync: dsw-admin dsw-publish dsw-submission ## Run dsw-admin, dsw-publish, then dsw-submission

##@ Image (docker)

image-build: ## Build the madmp image of this checkout (IMAGE=madmp:local)
	$(call run,docker build -t $(IMAGE) .)

##@ Docker (compose.yaml, its values from .env)

# The servers of STACK_SERVERS, as the profiles of compose.
docker-up: ## Build the madmp image, start the stack, wait until healthy
	$(call run,COMPOSE_PROFILES=$(call setting,STACK_SERVERS) $(COMPOSE) up -d --wait --build)

docker-down: ## Stop the stack, keep its volumes
	$(call run,$(COMPOSE_ALL) down)

docker-ps: ## Show the containers and their health
	$(call run,$(COMPOSE_ALL) ps -a)

docker-logs: ## Follow the logs (s=<name>), or print the last n=<lines>
	$(COMPOSE_ALL) logs $(if $(n),--no-color --tail $(n),-f) $(s)

docker-reset: ## Stop the stack and delete its volumes (its data)
	printf 'Delete the volumes of the stack, its databases and its bucket? [y/N] ' && read ans && [ "$$ans" = y ]
	$(call run,$(COMPOSE_ALL) down -v)

##@ k3d (the local Kubernetes cluster, kubernetes/k3d.yaml)

k3d-up: ## Create the local Kubernetes cluster
	$(call run,k3d cluster create --config kubernetes/k3d.yaml $(K3D_ARGS) --wait)

# The current context unset when it was the cluster's, any other left as is.
k3d-down: ## Delete the cluster and everything on it
	current="$$(kubectl config current-context 2>/dev/null || true)"; \
	k3d cluster delete $(CLUSTER); \
	if [ "$$current" = $(CONTEXT) ]; then kubectl config unset current-context; fi; \
	echo

##@ Kubernetes (the k3d cluster, ENV_FILE=kubernetes/.env)

# The values against the schema of the chart, the chart, then the objects it
# builds, each against the schema of its kind, which kubeconform downloads.
k8s-check: ## Check the values, the chart and its objects, no cluster
	$(call run,$(VALUES) | helm lint --quiet --strict $(CHART) -f - && \
		objects="$$($(VALUES) | helm template madmp $(CHART) -f -)" && \
		printf '%s\n' "$$objects" | kubeconform -strict -summary -kubernetes-version $(KUBERNETES_VERSION))

k8s-up: ## Build the madmp image, import it into k3d, deploy, wait
	$(call run,$(WITH_VALUES) bash kubernetes/scripts/prepare.sh)

k8s-down: ## Stop the stack, keep its disks, Secret and ConfigMap
	$(call run,$(KUBECTL) scale deployment --all --replicas=0)

k8s-ps: ## Show the pods, their state and the last events
	$(call run,$(KUBECTL) get pods)
	$(call run,$(KUBECTL) get events --sort-by=.lastTimestamp | tail -20)

# By label: the pods of s, a service or a task run as a Job
# (dsw-server-prepare), or without s every pod of the stack.
k8s-logs: ## Follow the logs (s=<name>), or print the last n=<lines>
	$(KUBECTL) logs $(if $(n),--tail $(n),-f) --all-containers --prefix --max-log-requests 20 \
		-l $(if $(s),app=$(s),app.kubernetes.io/part-of=madmp)

k8s-reset: ## Delete the stack and its disks (its data)
	printf 'Delete the namespace $(NAMESPACE) and its disks? [y/N] ' && read ans && [ "$$ans" = y ]
	echo "Deleting, returns once everything is gone..."
	$(call run,kubectl --context $(CONTEXT) delete namespace $(NAMESPACE) --ignore-not-found --timeout=5m)

##@ Documentation (mkdocs.yml, docs/)

docs-serve: ## Serve the site on 127.0.0.1:8000, reloaded on save
	NO_MKDOCS_2_WARNING=1 $(RUN) --group docs mkdocs serve

docs-build: ## Build the site into site/, every warning an error
	$(call run,NO_MKDOCS_2_WARNING=1 $(RUN) --group docs mkdocs build --strict)

##@ Tests

test-unit: ## Run the tests that need only the repository
	$(call run,$(RUN) pytest tests/unit -q)

test-integration: ## Run the tests that need a PostgreSQL (docker)
	$(call run,$(RUN) pytest tests/integration -q)

test-coverage: ## Run both, list the lines left uncovered, fail under 95%
	$(call run,$(RUN) pytest tests/unit tests/integration -q --cov $(ARGS))

# On a test stack: the DMP versions it stores are kept.
test-smoke: ## Follow a researcher on a running stack (DMP_API=<address>)
	$(call run,DMP_API=$(DMP_API) $(RUN_ENV) pytest tests/smoke -q)

##@ CI

ci: lint pre-commit validate-all packages-generate test-coverage k8s-check docs-build ## Everything the CI checks, in this order

##@ Cleanup

clean: ## Remove the caches, the coverage data and the site, keep .venv
	find . -type d -name __pycache__ -not -path "./.venv/*" -exec rm -rf {} +
	rm -rf .venv/.pytest_cache .venv/.ruff_cache .venv/.coverage .venv/htmlcov site
	$(call run,echo "Cleaning Done.")
