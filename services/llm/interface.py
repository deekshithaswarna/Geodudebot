from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Optional


@dataclass
class MealEstimate:
    description: str
    calories: int
    protein_g: float
    carbs_g: float
    fat_g: float
    confidence: float
    clarification_needed: Optional[str]


@dataclass
class Message:
    role: str   # "user" | "assistant"
    content: str


class LLMUnavailableError(Exception):
    pass


class LLMProvider(ABC):

    @abstractmethod
    async def estimate_meal(
        self,
        image_bytes: Optional[bytes],
        description: Optional[str],
        context: dict,
    ) -> MealEstimate: ...

    @abstractmethod
    async def chat(
        self,
        messages: list[Message],
        system_prompt: str,
    ) -> str: ...
