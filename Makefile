.PHONY: clean run run_example evaluation cnf_evaluation beta_evaluation loop_evaluation

run:
	cargo run

evaluation: cnf_evaluation beta_evaluation loop_evaluation

cnf_evaluation:
	.venv/bin/python scripts/eval_cnf.py run
	.venv/bin/python scripts/eval_cnf.py plot

beta_evaluation:
	.venv/bin/python scripts/eval_beta.py run
	.venv/bin/python scripts/eval_beta.py plot
	.venv/bin/python scripts/eval_beta.py loc

loop_evaluation:
	.venv/bin/python scripts/eval_tiling.py run
	.venv/bin/python scripts/eval_tiling.py elevate
	.venv/bin/python scripts/eval_tiling.py plot

info_run:
	env RUST_LOG=info cargo run

run_example:
	env RUST_LOG=info cargo run -- examples/test.dull

bench:
	cargo bench

small_bench:
	BENCH_MODE=small cargo bench

compare_koehler:
	python3 scripts/random/run_koehler_comparison.py

plots_koehler:
	python3 scripts/random/run_koehler_comparison.py --plots-only

open_html:
	open ./report/html/index.html

run_lchoice:
	RUST_LOG=info cargo run -- --input "(Mul x 1)" ./benches/cases/dull_programs/random/strategies/lchoice_strategy.dull

run_seq:
	RUST_LOG=info cargo run -- --input "(Add (Neg 0) (Neg (Neg x)))" ./benches/cases/dull_programs/random/strategies/seq_strategy.dull

run_try:
	RUST_LOG=info cargo run -- --input "(Add x 0)" ./benches/cases/dull_programs/random/strategies/try_strategy.dull

strategies:
	BENCH_MODE=strategy cargo bench

clean:
	@echo "The following .png files will be deleted:"
	@find . -type f -name '*.png' -print
	@printf "Delete them? [Y/n] "; \
	read answer; \
	if [ "$$answer" = "Y" ] || [ "$$answer" = "y" ]; then \
		find . -type f -name '*.png' -delete; \
		rm -rf ./img; \
		echo "Deleted."; \
	else \
		echo "Aborted."; \
	fi
	rm -rf ./report

TARGET_DIR = report
KEEP_FILE  = book.toml
.PHONY: clean-report
clean-report:
	@echo "Clean '$(TARGET_DIR)'... keep '$(KEEP_FILE)'"
	@if [ -d "$(TARGET_DIR)" ]; then \
		find "$(TARGET_DIR)" -maxdepth 1 ! -name "$(TARGET_DIR)" ! -name "$(KEEP_FILE)" -exec rm -rf {} +; \
	else \
		echo "Directory '$(TARGET_DIR)' does not exist."; \
	fi
