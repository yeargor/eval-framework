# eval-framework

![img.png](sources/img.png)
![img_1.png](sources/img_1.png)

## Setup

```bash
cp .env.example .env
uv sync
```

## HITL agent chat

```bash
uv run python -m agent.main
```

## Baseline live eval

```bash
uv run python -m eval_framework.runner \
  --dataset-cases-path eval_framework/cases/examples.json \
  --baseline-live-only \
  --output-dir eval_framework/artifacts
```

## Canonical comparison run

```bash
uv run python -m eval_framework.runner \
  --dataset-cases-path eval_framework/cases/examples.json \
  --operator-candidate-manifest-path eval_framework/artifacts/<run>.operator_candidate_manifest.json \
  --output-dir eval_framework/artifacts
```
