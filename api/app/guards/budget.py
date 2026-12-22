def within_budget(steps: int, cost_usd: float, max_steps: int, max_cost: float) -> bool:
    return steps <= max_steps and cost_usd <= max_cost
