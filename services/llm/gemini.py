"""
Gemini 2.5 Flash implementation of LLMProvider.
Handles rate-limit retries and quota tracking.
"""
import asyncio
import base64
import json
import logging
from typing import Optional

import google.generativeai as genai
from google.api_core.exceptions import ResourceExhausted, GoogleAPIError

from config import config
from services.llm.interface import LLMProvider, LLMUnavailableError, MealEstimate, Message

logger = logging.getLogger(__name__)

_RETRY_DELAYS = (2, 4, 8)

_MEAL_SYSTEM = """You are a nutrition expert. Estimate the calories and macronutrients
(protein, carbs, fat in grams) in the meal shown. Be concise and accurate.
If genuinely ambiguous (portion size, hidden ingredients, sauces), formulate ONE
consolidated clarifying question. Otherwise set clarification_needed to null.

Respond ONLY with valid JSON matching this schema:
{
  "description": "brief meal description",
  "calories": <integer>,
  "protein_g": <float>,
  "carbs_g": <float>,
  "fat_g": <float>,
  "confidence": <float 0-1>,
  "clarification_needed": <string or null>
}"""


class GeminiProvider(LLMProvider):

    def __init__(self) -> None:
        genai.configure(api_key=config.gemini_api_key)
        self._model = genai.GenerativeModel(config.llm_model)
        self._chat_model = genai.GenerativeModel(
            config.llm_model,
            system_instruction="You are Geodude, a personal fitness and nutrition coach. "
                               "Be direct, warm, and evidence-based. No guilt-tripping. "
                               "Celebrate consistency over perfection.",
        )

    async def _call_with_retry(self, fn, *args, **kwargs):
        last_exc = None
        for attempt, delay in enumerate((*_RETRY_DELAYS, None)):
            try:
                return await asyncio.to_thread(fn, *args, **kwargs)
            except ResourceExhausted as exc:
                last_exc = exc
                if delay is None:
                    break
                logger.warning("Gemini 429, retrying in %ss (attempt %d)", delay, attempt + 1)
                await asyncio.sleep(delay)
            except GoogleAPIError as exc:
                raise LLMUnavailableError(str(exc)) from exc
        raise LLMUnavailableError("Rate limit exceeded after retries") from last_exc

    async def estimate_meal(
        self,
        image_bytes: Optional[bytes],
        description: Optional[str],
        context: dict,
    ) -> MealEstimate:
        parts = []
        if image_bytes:
            parts.append({
                "inline_data": {
                    "mime_type": "image/jpeg",
                    "data": base64.b64encode(image_bytes).decode(),
                }
            })
        prompt_text = description or "Estimate the meal shown in the image."
        if context.get("calories_logged"):
            prompt_text += (
                f" (Context: user has logged {context['calories_logged']} kcal today "
                f"of a {context.get('calories_target', '?')} kcal target.)"
            )
        parts.append(prompt_text)

        def _call():
            return self._model.generate_content(
                [_MEAL_SYSTEM, *parts],
                generation_config=genai.GenerationConfig(
                    temperature=0.1,
                    response_mime_type="application/json",
                ),
            )

        response = await self._call_with_retry(_call)
        try:
            data = json.loads(response.text)
            return MealEstimate(
                description=data["description"],
                calories=int(data["calories"]),
                protein_g=float(data["protein_g"]),
                carbs_g=float(data["carbs_g"]),
                fat_g=float(data["fat_g"]),
                confidence=float(data.get("confidence", 0.8)),
                clarification_needed=data.get("clarification_needed"),
            )
        except (json.JSONDecodeError, KeyError) as exc:
            raise LLMUnavailableError(f"Unexpected response format: {exc}") from exc

    async def chat(self, messages: list[Message], system_prompt: str) -> str:
        history = [
            {"role": m.role, "parts": [m.content]}
            for m in messages[:-1]
        ]
        last = messages[-1].content

        def _call():
            session = self._chat_model.start_chat(history=history)
            return session.send_message(last)

        response = await self._call_with_retry(_call)
        return response.text


def get_provider() -> LLMProvider:
    if config.llm_provider == "gemini":
        return GeminiProvider()
    raise ValueError(f"Unknown LLM provider: {config.llm_provider}")
