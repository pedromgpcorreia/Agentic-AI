"""
tools.py — as ferramentas que os agentes podem chamar (@tool do CrewAI).

São só "embrulhos" das funções de economics.py: o CrewAI lê o nome, a
docstring e os argumentos para construir o "menu" que é enviado ao LLM.
"""
import json

from crewai.tools import tool

import economics


@tool("cournot_equilibrium_solver")
def cournot_equilibrium_solver(a: float, b: float, c1: float, c2: float) -> str:
    """
    Computes the exact analytical Cournot-Nash equilibrium for an asymmetric duopoly
    with linear inverse demand P = a - b*(q1 + q2). c1 is the entrant's (VeloGrid)
    marginal cost and c2 the incumbent's (MetroMove). Returns q1*, q2*, total fleet,
    equilibrium price and both firms' monthly profits. Ignores regulation.
    """
    return json.dumps(economics.cournot_equilibrium(a, b, c1, c2))


@tool("regulatory_and_retaliation_simulator")
def regulatory_and_retaliation_simulator(
    q1: float, q2: float, a: float, b: float, c1: float,
    fleet_cap: float, discount_threshold: float,
) -> str:
    """
    Evaluates VeloGrid's monthly profit for a proposed fleet q1, holding the rival's
    fleet q2 fixed, under two real-world constraints:
    1) municipal fleet cap: if q1 + q2 > fleet_cap, VeloGrid is clipped to fleet_cap - q2;
    2) mandatory 15% social fare discount if VeloGrid's fleet exceeds discount_threshold.
    Call it several times to compare strategies (e.g. Cournot q1 vs. q1 = discount_threshold).
    """
    return json.dumps(economics.regulated_profit(q1, q2, a, b, c1, fleet_cap,
                                                 discount_threshold))


@tool("best_regulated_fleet_finder")
def best_regulated_fleet_finder(
    a: float, b: float, c1: float, q2: float,
    fleet_cap: float, discount_threshold: float,
) -> str:
    """
    Finds VeloGrid's profit-maximizing fleet size q1 given the rival's fleet q2,
    respecting the municipal fleet cap and the 15% discount above discount_threshold.
    Use it to verify the exact constrained optimum after comparing strategies.
    """
    return json.dumps(economics.best_regulated_fleet(a, b, c1, q2, fleet_cap,
                                                     discount_threshold))
