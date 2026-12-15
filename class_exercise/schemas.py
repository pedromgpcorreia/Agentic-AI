"""
schemas.py — os "contratos" entre agentes (equivalente moderno das ontologias FIPA).

Cada tarefa devolve um objeto validado por Pydantic, por isso o agente
seguinte recebe campos com nome e tipo certos, e não texto livre.
"""
from typing import Literal

from pydantic import BaseModel, Field


class MarketBrief(BaseModel):
    """Agente 1 (Researcher) -> Agente 2 (Quant)."""
    demand_intercept_a: float = Field(..., gt=0, description="Inverse demand intercept a")
    demand_slope_b: float = Field(..., gt=0, description="Inverse demand slope b")
    entrant_marginal_cost: float = Field(..., ge=0, description="VeloGrid marginal cost c1")
    incumbent_marginal_cost: float = Field(..., ge=0, description="MetroMove marginal cost c2")
    municipal_fleet_cap: int = Field(..., gt=0, description="Max combined vehicles allowed")
    discount_threshold: int = Field(..., gt=0,
                                    description="Fleet size above which the 15% discount applies")
    key_regulatory_notes: list[str] = Field(..., description="Summary of local rules")


class QuantitativeStrategy(BaseModel):
    """Agente 2 (Quant) -> Agentes 3 e 4. Números vindos do cournot_equilibrium_solver."""
    recommended_fleet_q1: float = Field(..., ge=0, description="Cournot-optimal VeloGrid fleet")
    expected_incumbent_q2: float = Field(..., ge=0, description="Predicted MetroMove fleet")
    projected_market_price: float = Field(..., ge=0, description="Equilibrium monthly price (EUR)")
    projected_monthly_profit: float = Field(..., description="VeloGrid monthly profit (EUR)")
    regulatory_cap_violated: bool = Field(..., description="True if q1 + q2 > municipal_fleet_cap")
    discount_threshold_exceeded: bool = Field(..., description="True if q1 > discount_threshold")
    rationale: str = Field(..., description="Game-theoretic justification")


class StrategyComparison(BaseModel):
    strategy: str = Field(..., description="e.g. 'Unconstrained Cournot', 'Stay at threshold'")
    fleet_q1: float
    effective_price_eur: float
    monthly_profit_eur: float
    social_discount_triggered: bool
    cap_binding: bool


class RiskAudit(BaseModel):
    """Agente 3 (Critic) -> Agente 4. Números vindos do regulatory_and_retaliation_simulator."""
    compared_strategies: list[StrategyComparison] = Field(..., min_length=2)
    constrained_optimal_q1: float = Field(..., ge=0,
                                          description="Best fleet once regulation is applied")
    constrained_optimal_profit: float
    threshold_cliff_detected: bool = Field(
        ..., description="True if crossing the discount threshold destroys profit"
    )
    competitive_and_regulatory_risks: list[str] = Field(..., min_length=2)
    data_gaps_or_assumptions: list[str]
    overall_risk_rating: Literal["LOW", "MEDIUM", "HIGH"]
