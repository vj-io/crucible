# Crucible. `make help` lists the targets.

PY      ?= .venv/bin/python
CRUCIBLE = $(PY) -m crucible
REPO    ?= click
# Output root for work/, tasks/, evidence/ ...; empty means the repository
# root. Another repository runs in its own root: REPO=zod OUT=portability/zod.
OUT     ?=
OUTARG   = $(if $(OUT),--out $(OUT))
TASKS    = $(if $(OUT),$(OUT)/tasks,tasks)
REPLAY   = dist/replay$(if $(OUT),/$(REPO))
EXAMPLE  = examples/tasks/click-bytesize-type
EVIDENCE = examples/evidence/click-bytesize-type

.PHONY: help setup example baseline plan forge package harbor calibrate \
        report all verify replay audit lint clean

help:
	@grep -E '^[a-z-]+:.*##' $(MAKEFILE_LIST) | sed 's/:.*##/\t/'

PYTHON3 ?= python3

# The clone keeps upstream HEAD on purpose: G13 searches it for the feature.
# Tasks build from the pinned commit, which setup only checks is present.
setup: ## venv, pinned tools, a full clone of REPO (REPO=zod or REPO=jsoncpp for the others; PYTHON3=python3.12 to choose)
	@$(PYTHON3) -c 'import sys; sys.exit(sys.version_info < (3, 12))' || \
	  { echo "Python 3.12 or newer is required (harbor needs it): make setup PYTHON3=python3.12"; exit 1; }
	$(PYTHON3) -m venv .venv
	.venv/bin/pip install -q "harbor==0.25.0" "Jinja2==3.1.6" "PyYAML==6.0.4" \
	  "pydantic==2.14.4" "pytest==9.2.0" "ruff==0.17.6"
	@set -- $$($(PY) -c "from crucible.config import load_config; r = load_config().repos['$(REPO)']; print(r.url, r.base_commit)") && \
	  test -n "$$2" && \
	  { test -d repos/$(REPO) || git clone "$$1" repos/$(REPO); } && \
	  git -C repos/$(REPO) cat-file -e "$$2^{commit}" && \
	  echo "repos/$(REPO): full clone, pinned commit $$2 present"

example: ## pre-gate on the worked example; must stay green
	$(PY) tools/local_gate.py --task $(EXAMPLE) --repo repos/click \
	  --python "$(abspath $(PY))" \
	  --patches $(EVIDENCE)/wrong_patches --tamper $(EVIDENCE)/tamper_probes

baseline: ## build the image, run the suite 3 times, save the stable pass list
	$(CRUCIBLE) baseline --repo $(REPO) $(OUTARG)

plan: ## choose candidate slots that differ on purpose
	$(CRUCIBLE) plan --repo $(REPO) $(OUTARG)

forge: ## write candidates and run them through the gates and repair loop (CANDIDATE=id for one)
	$(CRUCIBLE) forge --repo $(REPO) $(OUTARG) $(if $(CANDIDATE),--candidate $(CANDIDATE))

package: ## render Harbor task packages into tasks/
	$(CRUCIBLE) package --repo $(REPO) $(OUTARG)

harbor: ## harbor lint, then the official nop and oracle commands, 3 runs each
	$(CRUCIBLE) harbor --repo $(REPO) $(OUTARG) --runs 3

calibrate: ## agent solve rates per task and model (optional)
	$(CRUCIBLE) calibrate --repo $(REPO) $(OUTARG)

report: ## certificates, funnel, variation matrix, dashboard
	$(CRUCIBLE) report --repo $(REPO) $(OUTARG)

all: ## the whole pipeline: baseline, plan, forge, package, harbor, report
	$(CRUCIBLE) all --repo $(REPO) $(OUTARG)

verify: ## re-run the executable gates on tasks/ with Docker only; no model calls (ARGS=--harbor adds the Harbor matrix)
	CRUCIBLE_MODE=replay $(CRUCIBLE) verify --repo $(REPO) $(OUTARG) $(ARGS)

replay: ## rebuild tasks/ from the ledger into dist/replay (dist/replay/<REPO> with OUT) and compare hashes
	CRUCIBLE_MODE=replay $(CRUCIBLE) all --repo $(REPO) --out $(REPLAY) --no-harbor
	$(CRUCIBLE) report --compare $(TASKS) $(REPLAY)/tasks

audit: ## novelty of the shipped tasks re-checked against upstream HEAD
	$(CRUCIBLE) audit --repo $(REPO) $(OUTARG)

lint: ## ruff, and harbor lint on every task
	.venv/bin/ruff check crucible tools
	for t in $(TASKS)/* $(EXAMPLE); do .venv/bin/harbor lint $$t || exit 1; done

clean:
	rm -rf work dist jobs
