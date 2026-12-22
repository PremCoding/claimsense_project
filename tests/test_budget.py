from api.app.guards.budget import calculate_cost_usd, estimate_cost_usd, within_budget


def test_cost_calculation_uses_separate_input_and_output_rates():
    assert calculate_cost_usd(1_000_000, 500_000, 0.15, 0.60) == 0.45


def test_estimated_cost_reserves_completion_tokens():
    prompt, completion, cost = estimate_cost_usd("a" * 400, 100, 0.15, 0.60)
    assert prompt == 100
    assert completion == 100
    assert round(cost, 8) == 0.000075


def test_budget_boundary_is_inclusive():
    assert within_budget(12, 0.02, 12, 0.02)
    assert not within_budget(12, 0.020001, 12, 0.02)


def test_assessment_skips_llm_when_preflight_cost_exceeds_limit():
    from api.app.agent.nodes.core import assess_coverage

    class NeverCalled:
        def with_structured_output(self, *args, **kwargs):
            raise AssertionError("LLM should not be called when estimate exceeds budget")

    result = assess_coverage(
        {"redacted_statement": "A short claim statement", "retrieved_clauses": []},
        NeverCalled(), max_cost_usd=0.0000001,
        input_rate=0.15, output_rate=0.60, max_completion_tokens=512,
    )
    assert result["budget_exceeded"] is True
    assert result["prompt_tokens"] == 0
    assert result["cost_usd"] == 0.0
    assert result["estimated_cost_usd"] > 0.0000001
