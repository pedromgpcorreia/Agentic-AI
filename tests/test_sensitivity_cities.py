"""Verification of the intermediate cities used by sensitivity/cities.py (no LLM calls)."""
import networkx as nx

from aura.config import Config
from aura.model import AuraModel
from aura.network import build_transit_graph
from sensitivity.cities import city, intermediate_graph

CFG = Config(velogrid_controller="cournot")


def test_zero_shortcuts_is_the_radial_city():
    radial = build_transit_graph(CFG.with_(topology="radial"))
    g = intermediate_graph(CFG, 0, seed=3)
    assert set(map(frozenset, g.edges)) == set(map(frozenset, radial.edges))
    assert all(abs(g.nodes[n]["demand_a"] - radial.nodes[n]["demand_a"]) < 1e-9 for n in g)
    with city(g):                                   # the model with the injected graph = the plain radial run
        a = AuraModel(CFG.with_(seed=3)).run()
    b = AuraModel(CFG.with_(seed=3)).run()
    assert a["totals"]["VeloGrid"]["cumulative_profit"] == b["totals"]["VeloGrid"]["cumulative_profit"]


def test_shortcuts_are_nested_and_reach_small_world_density():
    small_world = build_transit_graph(CFG.with_(topology="small_world", seed=3))
    graphs = [intermediate_graph(CFG, k, seed=3) for k in range(9)]
    for k, g in enumerate(graphs):
        assert g.number_of_edges() == 12 + k and nx.is_connected(g)
        if k:
            assert set(graphs[k - 1].edges) <= set(g.edges)          # k+1 keeps the first k shortcuts
    assert graphs[-1].number_of_edges() == small_world.number_of_edges()
    assert graphs[0].nodes["Trindade"]["betweenness"] > graphs[-1].nodes["Trindade"]["betweenness"]
