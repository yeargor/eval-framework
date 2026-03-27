METRIC_KEYS: tuple[str, ...] = (
    "has_responded",
    "polite_tone",
)

EVALUATOR_REQUIRED_INPUT_PATHS: dict[str, list[str]] = {
    "has_responded": ["messages"],
    "polite_tone": ["messages"],
}
