"""Per-claim LLM token and USD budget accounting.

Rates are USD per one million tokens and are configurable because OpenAI-compatible
providers and model prices differ. The defaults are the standard gpt-4o-mini rates
used by this project; override them for a different model/provider.
"""
from __future__ import annotations



def within_budget(steps: int, cost_usd: float, max_steps: int, max_cost: float) -> bool:
    return steps <= max_steps and cost_usd <= max_cost


def calculate_cost_usd(prompt_tokens: int, completion_tokens: int,
                        input_usd_per_1m: float, output_usd_per_1m: float) -> float:
    return ((max(0, int(prompt_tokens)) * float(input_usd_per_1m)) +
            (max(0, int(completion_tokens)) * float(output_usd_per_1m))) / 1_000_000


def estimate_tokens(text: str) -> int:
    """Conservative portable estimate; actual provider usage replaces this value."""
    return max(1, (len(text) + 3) // 4)


def estimate_cost_usd(prompt_text: str, max_completion_tokens: int,
                      input_usd_per_1m: float, output_usd_per_1m: float) -> tuple[int, int, float]:
    input_tokens = estimate_tokens(prompt_text)
    output_tokens = max(0, int(max_completion_tokens))
    return input_tokens, output_tokens, calculate_cost_usd(
        input_tokens, output_tokens, input_usd_per_1m, output_usd_per_1m
    )
