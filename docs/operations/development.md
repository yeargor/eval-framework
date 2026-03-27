## Development Notes

- Prompt behavior is defined in the file referenced by `TARGET_PATH` (default: `agent/prompt.py`).

## Agent Execution Agreements

- For implementation sessions, prefer running non-destructive development commands directly (for example: `uv sync`, `uv run ...`, local test/eval scripts).
- If runtime environment variables are required by scripts, load them through `load_dotenv()` in Python entrypoints/utilities.
- If dependencies are missing, sync project dependencies from `pyproject.toml`:

```bash
uv sync
```
