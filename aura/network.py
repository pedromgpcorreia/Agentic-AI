"""
Layer 1: the urban transit graph of hubs, and its network metrics.  [D4, D5]

Two topologies over the SAME ten hubs, so that a comparison isolates the effect
of the network structure:
  * radial      - hub-and-spoke: every hub linked to Trindade, plus a few ring links
  * small_world - Watts-Strogatz ring (k=4, p=0.3) over the hubs in a fixed order
"""
import networkx as nx

from .config import Config


def _travel_minutes(i: int, j: int) -> float:
    """Stylised travel time between hubs i and j (index distance on the ring)."""
    n = 10
    ring = min(abs(i - j), n - abs(i - j))
    return 6.0 + 4.0 * ring


def build_transit_graph(cfg: Config) -> nx.Graph:
    """Return the hub graph with node attributes (district, a_v, population, betweenness)."""
    names = [h.name for h in cfg.hubs]
    g = nx.Graph()
    for h in cfg.hubs:
        g.add_node(h.name, district=h.district, base_demand_a=h.base_demand_a,
                   population=h.population)

    if cfg.topology == "radial":
        center = names[0]                       # Trindade
        for i, n in enumerate(names[1:], start=1):
            g.add_edge(center, n, travel_min=_travel_minutes(0, i))
        # a few outer links so the periphery is not only reachable via the centre
        for a, b in [(3, 4), (5, 6), (7, 8)]:
            g.add_edge(names[a], names[b], travel_min=_travel_minutes(a, b))
    elif cfg.topology == "small_world":
        ws = nx.connected_watts_strogatz_graph(len(names), k=4, p=0.3, seed=cfg.seed if cfg.graph_seed is None else cfg.graph_seed)
        for i, j in ws.edges():
            g.add_edge(names[i], names[j], travel_min=_travel_minutes(i, j))
    else:
        raise ValueError(f"unknown topology: {cfg.topology!r}")

    if not nx.is_connected(g):                  # guard recommended in the class guide
        raise ValueError("transit graph must be connected")

    btw = nx.betweenness_centrality(g, weight="travel_min", normalized=True)
    for n in g.nodes:
        g.nodes[n]["betweenness"] = btw[n]
        g.nodes[n]["demand_a"] = g.nodes[n]["base_demand_a"] * (1 + cfg.centrality_premium * btw[n])
    return g


def graph_summary(g: nx.Graph) -> dict:
    """Compact structural description (for the report and for prompts)."""
    return {
        "nodes": g.number_of_nodes(),
        "edges": g.number_of_edges(),
        "density": round(nx.density(g), 3),
        "avg_clustering": round(nx.average_clustering(g), 3),
        "avg_shortest_path_min": round(nx.average_shortest_path_length(g, weight="travel_min"), 1),
        "betweenness": {n: round(d["betweenness"], 3) for n, d in g.nodes(data=True)},
    }


def top_central_hubs(g: nx.Graph, k: int) -> list[str]:
    return sorted(g.nodes, key=lambda n: g.nodes[n]["betweenness"], reverse=True)[:k]
