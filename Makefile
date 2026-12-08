# KRA — common tasks. Run `make help` to list them.
.PHONY: help test benchmark run apply discover report insights stats

# Same interpreter choice as the ./kra launcher: KRA_PYTHON, pyenv, PATH, then the installed
# pyenv versions — the first one that can import pydantic (system python3 often cannot).
PYTHON ?= $(shell for p in "$$KRA_PYTHON" "$$(pyenv which python 2>/dev/null)" python3 python \
	$$(ls -1d "$${PYENV_ROOT:-$$HOME/.pyenv}"/versions/*/bin/python 2>/dev/null | sort -rV); do \
	[ -n "$$p" ] && "$$p" -c "import pydantic" >/dev/null 2>&1 && { echo "$$p"; break; }; done)

help:
	@echo "make test       - run every test suite"
	@echo "make benchmark  - benchmark the manual provider vs the Gold Standard"
	@echo "make discover   - Literature Discovery: new PubMed papers + recruiting trials (needs network)"
	@echo "make run        - run the full pipeline (ResearchRun: discover + consolidate + report + insight)"
	@echo "make apply      - apply the approvals ticked in Obsidian now (no new discovery) + refresh views"
	@echo "make report     - regenerate the current month's Executive Report"
	@echo "make insights   - regenerate the current month's Personal Insight"
	@echo "make stats      - show the knowledge-base dashboard"

# KRA_OBSIDIAN_DIR is unset so no suite can ever write into a real Obsidian vault.
test:
	@if [ -z "$(PYTHON)" ]; then echo "make: no Python with pydantic found (set KRA_PYTHON)"; exit 1; fi
	@for t in src/tests/test_*.py; do env -u KRA_OBSIDIAN_DIR "$(PYTHON)" "$$t" || exit 1; done

benchmark:
	./kra benchmark --model manual

discover:
	./kra discover

run:
	./kra run research

apply:
	./kra run research --no-discover
	./kra consulta
	./kra obsidian-sync --month $$(date +%Y-%m)

report:
	./kra report-month

insights:
	./kra insights-month

stats:
	./kra stats
