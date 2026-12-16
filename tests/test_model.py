"""Model-level checks: reproducibility, conservation and the switches."""
import pytest

from aura.config import Config
from aura.model import AuraModel


def run(**kw):
    m = AuraModel(Config(ticks=5, **kw))
    return m, m.run()


@pytest.mark.parametrize("topology", ["radial", "small_world"])
def test_runs_and_respects_city_cap(topology):
    m, s = run(topology=topology)
    for r in m.history:
        assert r["regulator"]["city_total_fleet"] <= m.cfg.city_fleet_cap + 1e-6
    assert len(m.history) == 5


def test_same_seed_same_result():
    _, a = run(seed=7)
    _, b = run(seed=7)
    assert a["totals"] == b["totals"]


def test_commuters_are_conserved():
    m, _ = run()
    n = sum(len(v) for v in m.commuters_by_hub.values())
    for r in m.history:
        assert r["firms"]["VeloGrid"]["riders"] + r["firms"]["MetroMove"]["riders"] == n


def test_no_word_of_mouth_means_no_switching():
    _, s = run(word_of_mouth=False)
    assert s["total_switches"] == 0


def test_guardrail_keeps_velogrid_equity():
    m, _ = run(velogrid_controller="cournot", sdg_guardrail=True)
    for r in m.history:
        assert r["regulator"]["equity_ratio_velogrid"] >= m.cfg.equity_threshold - 1e-3


def test_served_never_exceeds_capacity():
    m, _ = run()
    k = m.cfg.trips_per_vehicle
    for h in m.hubs:
        for f in ("VeloGrid", "MetroMove"):
            assert m.served[h][f] <= m.fleet[f][h] * k + 1e-9


# ---------------------------------------------------------------- [D4, D21]
def test_graph_seed_fixes_the_small_world_graph():
    from aura.config import Config
    from aura.network import build_transit_graph
    edges = lambda c: sorted(map(sorted, build_transit_graph(c).edges()))
    base = Config(topology="small_world")
    assert len({str(edges(base.with_(seed=s))) for s in range(5)}) > 1    # default: graph follows the run seed
    assert edges(base.with_(seed=0, graph_seed=7)) == edges(base.with_(seed=1, graph_seed=7))


def test_cournot_capped_controller_runs_and_beats_plain_rule():
    from aura.config import Config
    from aura.model import AuraModel
    plain = AuraModel(Config(velogrid_controller="cournot", seed=0)).run()["totals"]["VeloGrid"]
    capped = AuraModel(Config(velogrid_controller="cournot_capped", seed=0)).run()["totals"]["VeloGrid"]
    assert capped["controller"] == "cournot_capped"
    assert capped["cumulative_profit"] > plain["cumulative_profit"]
    assert plain["cumulative_benchmark_capped_profit"] >= plain["cumulative_benchmark_profit"]
