"""agents/llm_client.py - The ONLY module that talks to Gemini.

Why this file exists:
    - One place to configure model + key + call style (no scattered LLM code).
    - Agents accept an optional `llm_generate` callable, so tests can pass a
      fake function instead of calling the real API (dependency injection).
    - When no API key is set we raise LLMUnavailableError and callers fall
      back to deterministic rule-based logic - the system degrades, it
      doesn't crash.

How it connects: used by agents/complaint_agent.py and any other agent
that needs GenAI text generation.
"""

from google import genai
import config


class LLMUnavailableError(RuntimeError):
    """Raised when a Gemini call is requested but cannot be made."""


def generate_text(prompt: str) -> str:
    """Send a prompt to Gemini and return the raw text of the reply.

    Input:  prompt - the full instruction string to send.
    Output: the model's text response as a plain string.
    Raises: LLMUnavailableError if no API key is configured.
    """
    if not config.GEMINI_API_KEY:
        raise LLMUnavailableError("GEMINI_API_KEY is not set.")
    client = genai.Client(api_key=config.GEMINI_API_KEY)
    response = client.models.generate_content(model=config.GEMINI_MODEL, contents=prompt)
    return response.text or ""
