PY := .venv/bin/python

.PHONY: setup lint test cluster test-cluster bench-rules bench-llm report clean
setup:         ; python3 -m venv .venv && $(PY) -m pip install -q -e '.[dev]'
lint:          ; .venv/bin/ruff check .
test:          ; .venv/bin/pytest -q
cluster:       ; ./deploy/cluster.sh
test-cluster:  ; .venv/bin/pytest -q -m cluster
bench-rules:   ; $(PY) -m incident_bench bench --diagnosers rules --out results/rules-local.jsonl
bench-llm:     ; $(PY) -m incident_bench bench --diagnosers rules llm --out results/llm-local.jsonl
report:        ; $(PY) -m incident_bench report results/*.jsonl --readme
clean:         ; kind delete cluster --name incident-bench --kubeconfig .state/admin.kubeconfig
