import math

SYSTEM_AND_META_OVERHEAD_CHARS = 4000

# Model narxlari: (input_usd_per_token, output_usd_per_token)
# Fikrlash (thoughtsTokenCount) va yakuniy javob (candidatesTokenCount)
# Gemini billing qoidasiga ko'ra output_usd_per_token tarifida hisoblanadi.
GEMINI_MODEL_PRICING: dict[str, tuple[float, float]] = {
    "gemini-2.0-flash": (0.10 / 1_000_000, 0.40 / 1_000_000),
    "gemini-2.5-flash": (0.15 / 1_000_000, 0.60 / 1_000_000),
    "gemini-2.5-flash-lite": (0.10 / 1_000_000, 0.40 / 1_000_000),
    "gemini-2.5-pro": (1.25 / 1_000_000, 10.00 / 1_000_000),
    "gemini-3-flash-preview": (0.15 / 1_000_000, 0.60 / 1_000_000),
    "gemini-3-pro-preview": (1.25 / 1_000_000, 10.00 / 1_000_000),
    "gemini-3.1-pro-preview": (1.25 / 1_000_000, 10.00 / 1_000_000),
}

ALLOWED_THINKING_LEVELS = ("MINIMAL", "LOW", "MEDIUM", "HIGH")


def get_model_pricing(model_name: str) -> tuple[float, float] | None:
    cleaned = model_name.strip()
    if cleaned.startswith("models/"):
        cleaned = cleaned[len("models/") :]
    return GEMINI_MODEL_PRICING.get(cleaned)


def compute_worst_case_cost_usd(
    model_name: str,
    max_context_chars: int,
    max_output_tokens: int,
    prompt_tokens: int | None = None,
) -> float:
    """
    Maksimal (worst-case) xarajatni hisoblaydi.
    - maxOutputTokens fikrlash va yakuniy javobni birgalikda cheklagani uchun
      chiqish tokenlari ikki marta ko'paytirilmaydi (faqat max_output_tokens olinadi).
    - Kirish tokenlari uchun aniq countTokens berilmasa, 1 belgi = 1 token
      konservativ yuqori chegara ishlatiladi.
    """
    pricing = get_model_pricing(model_name)
    if pricing is None:
        raise ValueError(f"Model narxi noma’lum: {model_name}")
    in_rate, out_rate = pricing

    if prompt_tokens is not None and prompt_tokens > 0:
        max_in_tokens = prompt_tokens
    else:
        max_in_tokens = max(1, int(math.ceil(max_context_chars + SYSTEM_AND_META_OVERHEAD_CHARS)))

    max_out_tokens = max(1, int(max_output_tokens))
    return round((max_in_tokens * in_rate) + (max_out_tokens * out_rate), 6)


def compute_actual_gemini_cost_usd(
    model_name: str,
    input_tokens: int,
    output_tokens: int,
    thoughts_tokens: int = 0,
) -> float:
    """
    Gemini usageMetadata asosida taxminiy haqiqiy narxni hisoblaydi.
    candidatesTokenCount va thoughtsTokenCount bir martadan qo'shiladi (ikki marta emas).
    """
    pricing = get_model_pricing(model_name)
    if pricing is None:
        raise ValueError(f"Model narxi noma’lum: {model_name}")
    in_rate, out_rate = pricing
    in_tok = max(0, int(input_tokens))
    billable_out_tok = max(0, int(output_tokens)) + max(0, int(thoughts_tokens))
    return round((in_tok * in_rate) + (billable_out_tok * out_rate), 6)
