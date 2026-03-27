# Runtime Configuration

Runtime config models are defined in `config.py`.

By default, local variables are auto-loaded from `.env` via `load_dotenv(..., override=False)`.
Process-level environment variables still take precedence over `.env` values.

## Target Prompt

- `TARGET_PATH` (default: `agent/prompt.py`)

`TARGET_PATH` defines the only prompt file candidates are allowed to modify.

## Agent LLM

- `AGENT_MODEL`
- `AGENT_DISABLE_STREAMING`
- `AGENT_TEMPERATURE`
- `AGENT_REASONING_EFFORT`
- `AGENT_VERBOSITY`

## Eval Judge LLM

Judge settings are isolated from runtime agent settings:

- `EVAL_JUDGE_PROVIDER` (`openai` or `openrouter`, default `openai`)
- `EVAL_JUDGE_MODEL` (default `gpt-5.2`)
- `EVAL_JUDGE_DISABLE_STREAMING` (default `true`)
- `EVAL_JUDGE_TEMPERATURE` (default `0.0`)
- `EVAL_JUDGE_REASONING_EFFORT` (default `low`)
- `EVAL_JUDGE_VERBOSITY` (optional)

Provider credentials:

- For `EVAL_JUDGE_PROVIDER=openai`, set `OPENAI_API_KEY`.
- For `EVAL_JUDGE_PROVIDER=openrouter`, set `OPENROUTER_API_KEY`.

## Eval Runtime Knobs

- `EVAL_JUDGE_REQUEST_TIMEOUT_SEC` (default `45`)
- `EVAL_JUDGE_MAX_RETRIES` (default `2`)
- `EVAL_JUDGE_RETRY_BACKOFF_SEC` (default `1.0`)
- `EVAL_JUDGE_MIN_INTERVAL_MS` (default `0`)
- `EVAL_SHARD_CONCURRENCY` (default `1`)
- `EVAL_CANDIDATE_MIN_INTERVAL_MS` (default `0`)

## Change Checklist

If you add or rename env vars in `config.py`:

- Update this file.
- Update `.env.example`.
