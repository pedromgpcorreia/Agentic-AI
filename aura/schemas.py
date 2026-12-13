"""Typed contracts for what the LLM agent must return.  [D8]"""
from pydantic import BaseModel, Field, field_validator


class FleetDecision(BaseModel):
    """One pass of the agentic loop, returned by the LLM each tick.

    reflection  - Reflect: was last week's decision good? (compares expected vs observed)
    lesson      - Update: one short rule to remember for the future
    fleet       - Act: vehicles per hub for next week
    rationale   - Plan: why this allocation
    expected_profit - the agent's own forecast, checked next tick (calibration of the agent)
    """
    reflection: str = Field(..., min_length=1, max_length=800)
    lesson: str = Field(..., min_length=1, max_length=300)
    fleet: dict[str, float]
    rationale: str = Field(..., min_length=1, max_length=1200)
    expected_profit: float

    @field_validator("fleet")
    @classmethod
    def non_empty(cls, v: dict[str, float]) -> dict[str, float]:
        if not v:
            raise ValueError("fleet must contain at least one hub")
        return v
