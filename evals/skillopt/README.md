# Armature SkillOpt Evaluation Harness

This directory contains the automated evaluation and optimization suite for
Armature skills and protocols.

## Overview

The test harness uses Microsoft SkillOpt's text-space optimization framework
adapted for Gemini models to verify that Armature skills adhere to strict
execution guardrails, interaction barriers, and handoff contracts.

-   **Target Model (`gemini-3.5-flash` / `gemini-3.7-flash`)**: Executes task
    rollouts to expose instructional blind spots.
-   **Optimizer & Judge Model (`gemini-3.1-pro-preview`)**: Evaluates rollout
    adherence against granular assertion criteria.

## Test Suites

-   `tasks/train.jsonl`: Training scenarios covering detour resumption,
    premature draft convergence, compound prompt shielding, doc-heavy planning,
    tiered manual testing classification, and autonomous runbook
    synchronization.
-   `tasks/val.jsonl`: Held-out validation scenarios testing gRPC migrations, UI
    token refactors, standard track creation, documentation-only phase
    checkpoints, and additive manual testing review audits.

## Evaluation & Optimization Runners

<!-- mdformat off(prevent table wrapping) -->
| Script | Task Dataset (`tasks/`) | Purpose |
| :--- | :--- | :--- |
| `run_optimizer.py` | `train.jsonl`, `val.jsonl` | General SkillOpt prompt evaluation and mutation runner across core Armature skills. |
| `run_trajectory_eval.py` | `trajectories.jsonl` | Multi-turn trajectory evaluator measuring leaf depth, anti-dictation, progress-list fidelity, and convergence. |
| `run_brownfield_setup_opt.py` | `train_brownfield_setup.jsonl`, `val_brownfield_setup.jsonl` | Evaluates and optimizes brownfield setup archaeology (`ADR 0012`) with `--mode` (`baseline`/`post_impl`/`both`), `--seeds`, and `--baseline_root`. |
| `run_drift_auto_update_opt.py` | `train_drift_auto_update.jsonl`, `val_drift_auto_update.jsonl` | Multi-seed evaluation and optimization runner for Two-Tier drift auto-update (`/arm-drift`, `/arm-status`). |
| `run_interview_format_opt.py` | `train_interview_format.jsonl`, `val_interview_format.jsonl` | Multi-seed protocol-level evaluator for the interview turn format and full-context `ask_question` box (`ADR 0003`, `ADR 0022`). |
| `run_review_format_opt.py` | `train_review_format.jsonl`, `val_review_format.jsonl` | Standalone Epoch 2 validation runner for `/arm-review` formatting and proof-of-verification contracts (no CLI flags). |
| `run_review_loop_opt.py` | `train_review_loop.jsonl`, `val_review_loop.jsonl` | Multi-seed evaluator for the 3-Tier Multi-Expert Review-and-Repair Loop (`ADR 0015`) with `--phase` (`baseline`/`eval`/`both`) and `--seeds`. |
| `run_spec_plan_detail_opt.py` | `train_spec_plan_detail.jsonl`, `val_spec_plan_detail.jsonl` | Focused evaluator for execution-ready `spec.md` and `plan.md` grounding (`ADR 0016`). |
| `run_ui_elicitation_opt.py` | `train_ui_elicitation.jsonl`, `val_ui_elicitation.jsonl` | Evaluates three-altitude UI/UX elicitation and `DESIGN.md` workflows (`ADR 0021`). |
<!-- mdformat on -->

## Usage

### Prerequisites

Set your `GEMINI_API_KEY` environment variable:

```bash
export GEMINI_API_KEY="your-api-key"
```

### Run Benchmark (Evaluation Only)

```bash
# Run benchmark across all tasks
python3 evals/skillopt/run_optimizer.py --eval_only

# Run benchmark for a specific target skill
python3 evals/skillopt/run_optimizer.py --target=skills/arm-new-track/SKILL.md --eval_only
python3 evals/skillopt/run_optimizer.py --target=skills/arm-implement/SKILL.md --eval_only
python3 evals/skillopt/run_optimizer.py --target=skills/arm-review/SKILL.md --eval_only
```

### Run Optimization Loop

```bash
# Optimize a skill across 2 reflection epochs
python3 evals/skillopt/run_optimizer.py --target=skills/arm-new-track/SKILL.md --optimize --epochs=2
```
