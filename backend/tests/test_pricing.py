"""
Unit tests for cost estimation.
"""

import pytest
from app.config.pricing import calculate_cost_usd


@pytest.mark.parametrize(
    "model,expected",
    [
        ("openai/gpt-oss-20b", 0.000754),
        ("openai/gpt-oss-120b", 0.001486),
        ("gemini-2.5-flash", 0.000165),  # no output rate listed: flat rate
        ("cohere/north-mini-code:free", 0.0),
    ],
)
def test_cost_bills_input_and_output_separately(model, expected):
    assert calculate_cost_usd(model, prompt_tokens=200, total_tokens=2200) == pytest.approx(expected)
