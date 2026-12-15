"""Follow-up query rewriting using bounded conversation history."""

from typing import Dict, List

from app.rag.llm_provider import BaseLLMProvider

REWRITE_SYSTEM_PROMPT = (
    "Rewrite the user's latest follow-up message into a concise standalone search query "
    "using the recent conversation context. Return ONLY the rewritten query text."
)


async def rewrite_query(
    question: str,
    history: List[Dict[str, str]],
    llm: BaseLLMProvider,
    enabled: bool = True,
) -> str:
    """Rewrite follow-up queries when history exists; skip for first message."""
    if not enabled or not history:
        return question

    recent = history[-6:]
    context_lines = [f"{turn['role'].upper()}: {turn['content']}" for turn in recent]
    prompt = "\n".join(context_lines) + f"\nUSER FOLLOW-UP: {question}\nSTANDALONE QUERY:"

    try:
        res = await llm.generate(REWRITE_SYSTEM_PROMPT, prompt)
        rewritten = res.text.strip().strip('"')
        return rewritten if rewritten else question
    except Exception:
        return question
