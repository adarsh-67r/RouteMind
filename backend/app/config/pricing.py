"""
Pricing configuration and calculation for RouteMind.
"""

# Input price per token (USD) for each model based on standard rates
PRICING_TABLE = {
    "gpt-4o-mini": 0.00000015,
    "gpt-4o": 0.0000025,
    "claude-3-5-sonnet": 0.000003,
    "claude-3-5-haiku": 0.0000008,
    "gemini-1.5-flash": 0.000000075,
    "gemini-2.5-flash": 0.000000075,
    "gemini-1.5-pro": 0.00000125,
    "gemini-2.5-pro": 0.00000125,
    "openai/gpt-oss-120b": 0.00000033,
    "openai/gpt-oss-20b": 0.00000017,
    "cohere/north-mini-code:free": 0.0,
    "north-mini-code": 0.0,
}

# Output price per token (USD).
# shortcut: models missing here bill output at the input rate, add theirs when their costs must be accurate
OUTPUT_PRICING_TABLE = {
    "openai/gpt-oss-120b": 0.00000071,
    "openai/gpt-oss-20b": 0.00000036,
}

DEFAULT_PRICE_PER_TOKEN = 0.000015  # Fallback price per token in USD


def calculate_cost_usd(model: str, prompt_tokens: int, total_tokens: int) -> float:
    """
    Calculate the estimated cost in USD from token usage and model pricing.
    Every non-prompt token counts as output, which includes reasoning tokens.
    """
    if not model:
        return round(total_tokens * DEFAULT_PRICE_PER_TOKEN, 8)

    model_lower = model.lower()
    input_price = output_price = DEFAULT_PRICE_PER_TOKEN

    for key, price in PRICING_TABLE.items():
        if key in model_lower:
            input_price = price
            output_price = OUTPUT_PRICING_TABLE.get(key, price)
            break

    output_tokens = total_tokens - prompt_tokens
    return round(prompt_tokens * input_price + output_tokens * output_price, 8)
