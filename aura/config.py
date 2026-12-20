"""
All model parameters in one place.

Every number here is a modelling decision. Each one is explained (and, where
relevant, justified) in DECISIONS.md, entry number in brackets, e.g. [D7].
Change values here, never inside the other modules.
"""
from dataclasses import dataclass, field, replace


@dataclass(frozen=True)
class Hub:
    """A transit hub (node of the urban graph)."""
    name: str
    district: str          # "core", "middle" or "periphery"  [D5]
    base_demand_a: float   # inverse-demand intercept before the centrality premium (EUR) [D6]
    population: float      # residents served, thousands (used by the SDG equity metric) [D11]


# [D5] Ten stylised Porto hubs. Demand intercepts are calibrated so that the
# average hub reproduces the class baseline (a = 140); see D6.
PORTO_HUBS: tuple[Hub, ...] = (
    Hub("Trindade",   "core",      165.0, 30.0),
    Hub("Aliados",    "core",      160.0, 25.0),
    Hub("Boavista",   "core",      155.0, 35.0),
    Hub("Asprela",    "middle",    145.0, 30.0),
    Hub("Matosinhos", "middle",    140.0, 45.0),
    Hub("Gaia",       "middle",    135.0, 50.0),
    Hub("Campanha",   "periphery", 125.0, 45.0),
    Hub("Paranhos",   "periphery", 125.0, 45.0),
    Hub("Ramalde",    "periphery", 120.0, 40.0),
    Hub("Rio_Tinto",  "periphery", 115.0, 45.0),
)


@dataclass(frozen=True)
class Config:
    # ---------------- switches (each one is also an ablation) ----------------
    topology: str = "radial"            # "radial" (hub-and-spoke) or "small_world"  [D4]
    velogrid_controller: str = "llm"    # "llm" or "cournot"                         [D2]
    metromove_controller: str = "cournot"  # "cournot" or "llm"                      [D2]
    llm_backend: str = "mock"           # "mock" (no API calls) or "openai" (any OpenAI-compatible endpoint) [D9]
    word_of_mouth: bool = True          # second network layer: social contagion   [D1]
    memory: bool = True                 # LLM agent remembers past episodes/lessons [D8]
    sdg_guardrail: bool = True          # Managing-Partner equity guardrail         [D11]
    guardrail_all_firms: bool = False   # what-if: the equity guardrail binds MetroMove too [D26]
    kill_switch: bool = True            # escape capsule: hand control back to Cournot [D12]
    board: bool = False                 # strategy board (class 4-agent crew) above the weekly agent [D15-D17]

    # ---------------- strategy board (merge with the class exercise) [D15-D20] ----------------
    board_every: int = 4                # meetings before weeks 1, 5, 9                  [D15]
    board_process: str = "sequential"   # "sequential" or "hierarchical" (class topology switch) [D18]
    board_sdgs: tuple[int, ...] = (10, 11)  # SDGs the brief must report (group decision pending) [D11, D17]
    board_max_retries: int = 2          # verifier rejections allowed per task before the fallback [D20]
    board_verbose: bool = False         # CrewAI console log

    # ---------------- cost shock (class "shock" scenario, mid-run) [D19] ----------------
    shock_week: int | None = None       # from this week: MetroMove subsidy + tighter city cap
    shock_cost_metromove: float = 22.0
    shock_city_cap: int = 1150

    # ---------------- time and randomness ----------------
    ticks: int = 12                     # one tick = one week; brief requires T >= 10 [D3]
    seed: int = 42
    graph_seed: int | None = None       # small-world graph seed; None = use `seed` (one graph per run) [D4]
    entry_fleet_share: float = 0.5      # VeloGrid enters with 50% of its Nash fleet; MetroMove starts at monopoly [D3]

    # ---------------- market (class baseline, Project Aura) [D6] ----------------
    hubs: tuple[Hub, ...] = PORTO_HUBS
    demand_slope_b: float = 0.5         # per hub; 10 identical hubs with b=0.5 == class market with b=0.05
    centrality_premium: float = 0.20    # a_v = base_a_v * (1 + premium * betweenness_v)
    cost_velogrid: float = 35.0         # c1, EUR per vehicle-month
    cost_metromove: float = 45.0        # c2

    # ---------------- regulator criteria (City Ordinance 2026-14 + extensions) [D10] ----------------
    city_fleet_cap: int = 1400          # total vehicles, both firms
    discount_threshold: int = 750       # firm fleet above this -> mandatory 15% social discount
    social_discount: float = 0.15
    hhi_dominance: float = 7500.0       # hub HHI (fleet shares, 0-10000) above this = dominance flag
    top_hubs_for_predation: int = 3     # predatory pricing checked at the most central hubs
    equity_threshold: float = 0.60      # SDG 10/11 Peripheral Access Equity Ratio minimum [D11]

    # ---------------- commuters and word of mouth [D7] ----------------
    trips_per_vehicle: float = 0.75     # rides one vehicle serves per tick (in agent-rides)
    ride_probability: float = 0.80      # chance a commuter rides in a tick
    friends_per_commuter: int = 6
    cross_hub_friend_share: float = 0.25  # share of friends living in an adjacent hub
    threshold_low: float = 0.20         # Granovetter threshold theta_i ~ U(low, high)
    threshold_high: float = 0.60
    p_switch_own: float = 0.30          # switch after an own stockout
    p_switch_social: float = 0.30       # switch when bad-news friends >= theta_i

    # ---------------- safeguards on agent decisions [D12] ----------------
    max_change_pct: float = 0.40        # max change of a hub fleet per tick (relative)
    min_step: float = 10.0              # ...but a hub can always move by this many vehicles
    firm_max_fleet: float = 1000.0      # fleet budget of one firm
    kill_ratio: float = 0.60            # LLM profit < 60% of the Cournot benchmark ...
    kill_patience: int = 3              # ... for 3 ticks in a row -> eject to Cournot

    # ---------------- LLM [D9] ----------------
    prompt_version: str = "v2"          # "v1" = first prompt (ambiguous labels), "v2" = clarified [D13]
    json_reminder: bool = True          # remind the JSON format after tool results [D14]
    temperature: float = 0.2
    max_tool_rounds: int = 4
    memory_episodes: int = 3            # recent episodes shown in full
    memory_lessons: int = 5             # lessons kept (most recent)

    def with_(self, **changes) -> "Config":
        """Return a copy with some parameters changed (frozen dataclass)."""
        return replace(self, **changes)


FIRMS = ("VeloGrid", "MetroMove")
