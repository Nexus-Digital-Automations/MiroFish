"""
Graph Analytics Engine for MiroFish
Computes PageRank, betweenness centrality, harmonic closeness, community detection,
structural balance, and echo chamber metrics from the knowledge graph.
"""

import math
import random
from collections import defaultdict, deque
from typing import Dict, List, Any, Optional, Tuple

from dataclasses import dataclass, field

from ..utils.logger import get_logger

logger = get_logger('mirofish.graph_analytics')

# Try to import networkx for optimized graph algorithms
try:
    import networkx as nx

    HAS_NETWORKX = True
except ImportError:
    HAS_NETWORKX = False
    logger.warning("networkx not installed; falling back to pure-Python graph algorithms")

# Try to import python-louvain for community detection
try:
    import community as community_louvain  # python-louvain package

    HAS_LOUVAIN = True
except ImportError:
    HAS_LOUVAIN = False
    logger.info("python-louvain not installed; will use fallback community detection")


@dataclass
class GraphAnalyticsReport:
    """Complete analytics report for a knowledge graph"""

    pagerank: Dict[str, float] = field(default_factory=dict)  # node_uuid -> raw PR score
    betweenness: Dict[str, float] = field(default_factory=dict)  # node_uuid -> normalized [0,1]
    harmonic_closeness: Dict[str, float] = field(default_factory=dict)  # node_uuid -> H_C score
    bridge_score: Dict[str, float] = field(default_factory=dict)  # node_uuid -> cross-type fraction
    influence_weights: Dict[str, float] = field(default_factory=dict)  # node_uuid -> [1,10] scaled
    communities: Dict[str, int] = field(default_factory=dict)  # node_uuid -> community_id
    modularity_q: float = 0.0
    cross_link_ratio: float = 0.0  # cross-community edges / total
    isolation_ratios: Dict[int, float] = field(default_factory=dict)  # community_id -> [0,1]
    imbalance_score: float = 0.0  # Heider structural balance
    echo_chambers: List[int] = field(default_factory=list)  # community_ids with iso > 0.75
    schema_completeness: float = 0.0
    node_count: int = 0
    edge_count: int = 0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "pagerank": self.pagerank,
            "betweenness": self.betweenness,
            "harmonic_closeness": self.harmonic_closeness,
            "bridge_score": self.bridge_score,
            "influence_weights": self.influence_weights,
            "communities": {str(k): v for k, v in self.communities.items()},
            "modularity_q": self.modularity_q,
            "cross_link_ratio": self.cross_link_ratio,
            "isolation_ratios": {str(k): v for k, v in self.isolation_ratios.items()},
            "imbalance_score": self.imbalance_score,
            "echo_chambers": self.echo_chambers,
            "schema_completeness": self.schema_completeness,
            "node_count": self.node_count,
            "edge_count": self.edge_count,
        }


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _get_entity_type(node: Dict[str, Any]) -> str:
    """Extract the entity type from a node's labels list.

    The entity type is the label that is NOT 'Entity'.
    Falls back to 'Entity' if no other label exists.
    """
    labels = node.get("labels") or []
    for label in labels:
        if label != "Entity":
            return label
    return "Entity"


def _is_edge_expired(edge: Dict[str, Any]) -> bool:
    """Check whether an edge has been marked as expired."""
    return edge.get("expired_at") is not None


def _build_adjacency(
    node_uuids: List[str],
    edges: List[Dict[str, Any]],
    directed: bool = False,
) -> Dict[str, List[str]]:
    """Build an adjacency list from edges.

    Args:
        node_uuids: list of node uuid strings.
        edges: list of edge dicts with source_node_uuid / target_node_uuid.
        directed: if False, treat as undirected (add both directions).

    Returns:
        {node_uuid: [neighbor_uuid, ...]}
    """
    adj: Dict[str, List[str]] = {uid: [] for uid in node_uuids}
    node_set = set(node_uuids)
    for e in edges:
        src = e.get("source_node_uuid")
        tgt = e.get("target_node_uuid")
        if src not in node_set or tgt not in node_set:
            continue
        adj[src].append(tgt)
        if not directed:
            adj[tgt].append(src)
    return adj


# ---------------------------------------------------------------------------
# PageRank
# ---------------------------------------------------------------------------

def compute_pagerank(
    nodes: List[Dict[str, Any]],
    edges: List[Dict[str, Any]],
    damping: float = 0.85,
    convergence: float = 1e-6,
    max_iterations: int = 100,
) -> Dict[str, float]:
    """Standard iterative PageRank.

    Args:
        nodes: list of node dicts (must contain 'uuid').
        edges: list of edge dicts (source_node_uuid, target_node_uuid).
        damping: damping factor (default 0.85).
        convergence: stop when L1 change < convergence.
        max_iterations: safety cap on iterations.

    Returns:
        {node_uuid: raw_pr_score} where scores sum to ~1.0.
    """
    if not nodes:
        return {}

    node_uuids = [n["uuid"] for n in nodes]

    if HAS_NETWORKX:
        G = nx.DiGraph()
        G.add_nodes_from(node_uuids)
        node_set = set(node_uuids)
        for e in edges:
            src = e.get("source_node_uuid")
            tgt = e.get("target_node_uuid")
            if src in node_set and tgt in node_set:
                G.add_edge(src, tgt)
        try:
            return dict(
                nx.pagerank(G, alpha=damping, tol=convergence, max_iter=max_iterations)
            )
        except Exception as exc:
            logger.warning(f"networkx pagerank failed, falling back to pure-Python: {exc}")

    # Pure-Python iterative PageRank
    n = len(node_uuids)
    idx = {uid: i for i, uid in enumerate(node_uuids)}

    # Build outgoing adjacency (directed)
    out_neighbors: Dict[int, List[int]] = {i: [] for i in range(n)}
    node_set = set(node_uuids)
    for e in edges:
        src = e.get("source_node_uuid")
        tgt = e.get("target_node_uuid")
        if src in node_set and tgt in node_set:
            out_neighbors[idx[src]].append(idx[tgt])

    pr = [1.0 / n] * n

    for _iteration in range(max_iterations):
        new_pr = [(1.0 - damping) / n] * n
        dangling_sum = 0.0

        for i in range(n):
            if not out_neighbors[i]:
                dangling_sum += pr[i]

        dangling_contribution = damping * dangling_sum / n

        for i in range(n):
            if out_neighbors[i]:
                share = damping * pr[i] / len(out_neighbors[i])
                for j in out_neighbors[i]:
                    new_pr[j] += share

        for i in range(n):
            new_pr[i] += dangling_contribution

        # Check convergence
        diff = sum(abs(new_pr[i] - pr[i]) for i in range(n))
        pr = new_pr
        if diff < convergence:
            break

    return {node_uuids[i]: pr[i] for i in range(n)}


# ---------------------------------------------------------------------------
# Betweenness Centrality (Brandes' algorithm)
# ---------------------------------------------------------------------------

def compute_betweenness(
    nodes: List[Dict[str, Any]],
    edges: List[Dict[str, Any]],
) -> Dict[str, float]:
    """Brandes' algorithm for betweenness centrality, O(V*E).

    Returns normalized scores in [0, 1].
    Handles disconnected graphs gracefully.
    """
    if not nodes:
        return {}

    node_uuids = [n["uuid"] for n in nodes]

    if HAS_NETWORKX:
        G = nx.Graph()
        G.add_nodes_from(node_uuids)
        node_set = set(node_uuids)
        for e in edges:
            src = e.get("source_node_uuid")
            tgt = e.get("target_node_uuid")
            if src in node_set and tgt in node_set:
                G.add_edge(src, tgt)
        try:
            return dict(nx.betweenness_centrality(G, normalized=True))
        except Exception as exc:
            logger.warning(f"networkx betweenness failed, falling back: {exc}")

    # Pure-Python Brandes
    n = len(node_uuids)
    idx = {uid: i for i, uid in enumerate(node_uuids)}
    adj = _build_adjacency(node_uuids, edges, directed=False)
    # Convert to index-based adjacency
    adj_idx: Dict[int, List[int]] = {}
    for uid, neighbors in adj.items():
        adj_idx[idx[uid]] = [idx[nb] for nb in neighbors]

    cb = [0.0] * n

    for s in range(n):
        # BFS from s
        stack: List[int] = []
        predecessors: Dict[int, List[int]] = {i: [] for i in range(n)}
        sigma = [0.0] * n
        sigma[s] = 1.0
        dist = [-1] * n
        dist[s] = 0
        queue = deque([s])

        while queue:
            v = queue.popleft()
            stack.append(v)
            for w in adj_idx[v]:
                if dist[w] < 0:
                    queue.append(w)
                    dist[w] = dist[v] + 1
                if dist[w] == dist[v] + 1:
                    sigma[w] += sigma[v]
                    predecessors[w].append(v)

        delta = [0.0] * n
        while stack:
            w = stack.pop()
            for v in predecessors[w]:
                delta[v] += (sigma[v] / sigma[w]) * (1.0 + delta[w])
            if w != s:
                cb[w] += delta[w]

    # Normalize: for undirected graph the factor is 2 / ((n-1)*(n-2))
    norm = (n - 1) * (n - 2) if n > 2 else 1.0
    if norm == 0:
        norm = 1.0
    return {node_uuids[i]: cb[i] / norm for i in range(n)}


# ---------------------------------------------------------------------------
# Harmonic Closeness Centrality
# ---------------------------------------------------------------------------

def compute_harmonic_closeness(
    nodes: List[Dict[str, Any]],
    edges: List[Dict[str, Any]],
) -> Dict[str, float]:
    """Harmonic closeness centrality.

    H_C(v) = sum(1/d(v,u) for u != v) / (|V|-1)

    BFS-based shortest paths; disconnected components contribute 0.
    """
    if not nodes:
        return {}

    node_uuids = [n["uuid"] for n in nodes]
    n = len(node_uuids)
    if n <= 1:
        return {uid: 0.0 for uid in node_uuids}

    if HAS_NETWORKX:
        G = nx.Graph()
        G.add_nodes_from(node_uuids)
        node_set = set(node_uuids)
        for e in edges:
            src = e.get("source_node_uuid")
            tgt = e.get("target_node_uuid")
            if src in node_set and tgt in node_set:
                G.add_edge(src, tgt)
        try:
            return dict(nx.harmonic_centrality(G))
        except Exception as exc:
            logger.warning(f"networkx harmonic_centrality failed, falling back: {exc}")

    idx = {uid: i for i, uid in enumerate(node_uuids)}
    adj = _build_adjacency(node_uuids, edges, directed=False)
    adj_idx: Dict[int, List[int]] = {}
    for uid, neighbors in adj.items():
        adj_idx[idx[uid]] = [idx[nb] for nb in neighbors]

    result: Dict[str, float] = {}

    for s in range(n):
        dist = [-1] * n
        dist[s] = 0
        queue = deque([s])
        while queue:
            v = queue.popleft()
            for w in adj_idx[v]:
                if dist[w] < 0:
                    dist[w] = dist[v] + 1
                    queue.append(w)

        hc = 0.0
        for t in range(n):
            if t != s and dist[t] > 0:
                hc += 1.0 / dist[t]

        result[node_uuids[s]] = hc / (n - 1)

    return result


# ---------------------------------------------------------------------------
# Bridge Score
# ---------------------------------------------------------------------------

def compute_bridge_score(
    nodes: List[Dict[str, Any]],
    edges: List[Dict[str, Any]],
) -> Dict[str, float]:
    """Bridge score: fraction of a node's edges that connect different entity types.

    bridge_score(v) = cross-type edges / total edges for v.
    """
    if not nodes:
        return {}

    node_type_map: Dict[str, str] = {n["uuid"]: _get_entity_type(n) for n in nodes}
    node_set = set(node_type_map.keys())

    total_edges: Dict[str, int] = defaultdict(int)
    cross_edges: Dict[str, int] = defaultdict(int)

    for e in edges:
        src = e.get("source_node_uuid")
        tgt = e.get("target_node_uuid")
        if src not in node_set or tgt not in node_set:
            continue

        total_edges[src] += 1
        total_edges[tgt] += 1

        if node_type_map[src] != node_type_map[tgt]:
            cross_edges[src] += 1
            cross_edges[tgt] += 1

    result: Dict[str, float] = {}
    for uid in node_type_map:
        t = total_edges.get(uid, 0)
        if t == 0:
            result[uid] = 0.0
        else:
            result[uid] = cross_edges.get(uid, 0) / t

    return result


# ---------------------------------------------------------------------------
# Community Detection
# ---------------------------------------------------------------------------

def detect_communities(
    nodes: List[Dict[str, Any]],
    edges: List[Dict[str, Any]],
) -> Tuple[Dict[str, int], float]:
    """Community detection using Louvain (if available), else label propagation,
    else connected components.

    Returns:
        ({node_uuid: community_id}, modularity_Q)
    """
    if not nodes:
        return {}, 0.0

    node_uuids = [n["uuid"] for n in nodes]
    node_set = set(node_uuids)

    # Build an undirected graph
    if HAS_NETWORKX:
        G = nx.Graph()
        G.add_nodes_from(node_uuids)
        for e in edges:
            src = e.get("source_node_uuid")
            tgt = e.get("target_node_uuid")
            if src in node_set and tgt in node_set:
                G.add_edge(src, tgt)

        # Try Louvain first
        if HAS_LOUVAIN:
            try:
                partition = community_louvain.best_partition(G)
                mod_q = community_louvain.modularity(partition, G)
                return partition, mod_q
            except Exception as exc:
                logger.warning(f"Louvain community detection failed: {exc}")

        # Fallback: label propagation (networkx built-in)
        try:
            communities_gen = nx.community.label_propagation_communities(G)
            partition: Dict[str, int] = {}
            for cid, comm in enumerate(communities_gen):
                for node in comm:
                    partition[node] = cid
            # Ensure all nodes are assigned
            for uid in node_uuids:
                if uid not in partition:
                    partition[uid] = max(partition.values(), default=-1) + 1
            mod_q = nx.community.modularity(G, [set(n for n, c in partition.items() if c == cid) for cid in set(partition.values())])
            return partition, mod_q
        except Exception as exc:
            logger.warning(f"Label propagation failed: {exc}")

        # Last resort: connected components
        try:
            partition = {}
            for cid, component in enumerate(nx.connected_components(G)):
                for node in component:
                    partition[node] = cid
            for uid in node_uuids:
                if uid not in partition:
                    partition[uid] = max(partition.values(), default=-1) + 1
            return partition, 0.0
        except Exception as exc:
            logger.error(f"Connected components failed: {exc}")

    # Pure-Python fallback: label propagation
    return _label_propagation_pure(node_uuids, edges)


def _label_propagation_pure(
    node_uuids: List[str],
    edges: List[Dict[str, Any]],
    max_iterations: int = 50,
) -> Tuple[Dict[str, int], float]:
    """Simple label propagation community detection (pure Python)."""
    adj = _build_adjacency(node_uuids, edges, directed=False)
    labels = {uid: i for i, uid in enumerate(node_uuids)}

    for _iteration in range(max_iterations):
        changed = False
        order = list(node_uuids)
        random.shuffle(order)

        for uid in order:
            neighbors = adj.get(uid, [])
            if not neighbors:
                continue
            # Count neighbor labels
            label_count: Dict[int, int] = defaultdict(int)
            for nb in neighbors:
                label_count[labels[nb]] += 1
            # Pick the most frequent label (break ties randomly)
            max_count = max(label_count.values())
            candidates = [lbl for lbl, cnt in label_count.items() if cnt == max_count]
            new_label = random.choice(candidates)
            if new_label != labels[uid]:
                labels[uid] = new_label
                changed = True

        if not changed:
            break

    # Renumber communities to 0..k-1
    unique_labels = sorted(set(labels.values()))
    remap = {old: new for new, old in enumerate(unique_labels)}
    partition = {uid: remap[lbl] for uid, lbl in labels.items()}

    # Compute modularity
    mod_q = _compute_modularity_pure(node_uuids, edges, partition)
    return partition, mod_q


def _compute_modularity_pure(
    node_uuids: List[str],
    edges: List[Dict[str, Any]],
    partition: Dict[str, int],
) -> float:
    """Compute modularity Q for a given partition (pure Python)."""
    node_set = set(node_uuids)
    edge_list = []
    for e in edges:
        src = e.get("source_node_uuid")
        tgt = e.get("target_node_uuid")
        if src in node_set and tgt in node_set:
            edge_list.append((src, tgt))

    m = len(edge_list)
    if m == 0:
        return 0.0

    # degree of each node (undirected)
    degree: Dict[str, int] = defaultdict(int)
    for src, tgt in edge_list:
        degree[src] += 1
        degree[tgt] += 1

    two_m = 2.0 * m
    q = 0.0
    for src, tgt in edge_list:
        if partition.get(src) == partition.get(tgt):
            q += 1.0 - (degree[src] * degree[tgt]) / two_m
    # Bidirectional: each edge counted once, so multiply by 2 and divide by 2m
    # Actually the standard formula is Q = (1/2m) * sum_ij [A_ij - ki*kj/2m] * delta(ci, cj)
    # For undirected edges traversed once:
    q = q / m  # equivalent to 2*sum / 2m

    return q


# ---------------------------------------------------------------------------
# Cross-Link Ratio
# ---------------------------------------------------------------------------

def compute_cross_link_ratio(
    edges: List[Dict[str, Any]],
    communities: Dict[str, int],
) -> float:
    """Fraction of edges that cross community boundaries.

    Only considers active (non-expired) edges.
    """
    if not edges or not communities:
        return 0.0

    total = 0
    cross = 0
    for e in edges:
        if _is_edge_expired(e):
            continue
        src = e.get("source_node_uuid")
        tgt = e.get("target_node_uuid")
        if src not in communities or tgt not in communities:
            continue
        total += 1
        if communities[src] != communities[tgt]:
            cross += 1

    return cross / total if total > 0 else 0.0


# ---------------------------------------------------------------------------
# Isolation Ratios
# ---------------------------------------------------------------------------

def compute_isolation_ratios(
    edges: List[Dict[str, Any]],
    communities: Dict[str, int],
) -> Dict[int, float]:
    """For each community C: isolation_ratio(C) = intra-community edges / total edges involving C.

    Higher ratio = more isolated (echo chamber).
    """
    if not edges or not communities:
        return {}

    intra: Dict[int, int] = defaultdict(int)
    total_involving: Dict[int, int] = defaultdict(int)

    for e in edges:
        if _is_edge_expired(e):
            continue
        src = e.get("source_node_uuid")
        tgt = e.get("target_node_uuid")
        if src not in communities or tgt not in communities:
            continue

        c_src = communities[src]
        c_tgt = communities[tgt]

        total_involving[c_src] += 1
        total_involving[c_tgt] += 1

        if c_src == c_tgt:
            intra[c_src] += 1  # This edge is intra for this community (counted once per edge)

    community_ids = set(communities.values())
    result: Dict[int, float] = {}
    for cid in community_ids:
        t = total_involving.get(cid, 0)
        if t == 0:
            result[cid] = 0.0
        else:
            result[cid] = intra.get(cid, 0) / t

    return result


# ---------------------------------------------------------------------------
# Structural Balance (Heider)
# ---------------------------------------------------------------------------

def compute_structural_balance(
    nodes: List[Dict[str, Any]],
    edges: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """Heider's structural balance theory on triangles.

    SUPPORTS edges = positive, OPPOSES edges = negative.
    A balanced triangle has 0 or 2 negative edges.

    Returns:
        {"imbalance_score": float, "balanced_triangles": int,
         "imbalanced_triangles": int, "total_triangles": int}
    """
    if not nodes or not edges:
        return {
            "imbalance_score": 0.0,
            "balanced_triangles": 0,
            "imbalanced_triangles": 0,
            "total_triangles": 0,
        }

    node_uuids = [n["uuid"] for n in nodes]
    node_set = set(node_uuids)

    # Determine edge sign: OPPOSES = negative, everything else = positive
    NEGATIVE_EDGE_TYPES = {"OPPOSES", "CONFLICTS_WITH", "CONTRADICTS", "AGAINST", "DISAGREES_WITH"}

    # Build undirected adjacency with sign info
    # adj[u][v] = sign (+1 or -1)
    adj_sign: Dict[str, Dict[str, int]] = defaultdict(dict)
    for e in edges:
        src = e.get("source_node_uuid")
        tgt = e.get("target_node_uuid")
        if src not in node_set or tgt not in node_set:
            continue
        if src == tgt:
            continue
        edge_name = (e.get("name") or "").upper()
        sign = -1 if edge_name in NEGATIVE_EDGE_TYPES else 1
        # Keep the first sign encountered (or could use last; either is fine)
        if tgt not in adj_sign[src]:
            adj_sign[src][tgt] = sign
        if src not in adj_sign[tgt]:
            adj_sign[tgt][src] = sign

    # Find all triangles
    # Use adjacency sets for efficient lookup
    adj_sets: Dict[str, set] = defaultdict(set)
    for u in adj_sign:
        adj_sets[u] = set(adj_sign[u].keys())

    balanced = 0
    imbalanced = 0
    checked = set()

    sorted_nodes = sorted(adj_sign.keys())
    for u in sorted_nodes:
        for v in adj_sets[u]:
            if v <= u:
                continue
            common = adj_sets[u] & adj_sets[v]
            for w in common:
                if w <= v:
                    continue
                tri_key = (u, v, w)
                if tri_key in checked:
                    continue
                checked.add(tri_key)

                s_uv = adj_sign[u].get(v, 1)
                s_vw = adj_sign[v].get(w, 1)
                s_uw = adj_sign[u].get(w, 1)
                product = s_uv * s_vw * s_uw

                if product > 0:
                    # Balanced: 0 or 2 negative edges (product positive)
                    balanced += 1
                else:
                    imbalanced += 1

    total_tri = balanced + imbalanced
    imbalance_score = imbalanced / total_tri if total_tri > 0 else 0.0

    return {
        "imbalance_score": imbalance_score,
        "balanced_triangles": balanced,
        "imbalanced_triangles": imbalanced,
        "total_triangles": total_tri,
    }


# ---------------------------------------------------------------------------
# Influence Weight Normalization
# ---------------------------------------------------------------------------

def normalize_influence_weight(
    pagerank_scores: Dict[str, float],
    node_uuids: Optional[List[str]] = None,
) -> Dict[str, float]:
    """Map PageRank scores to [1, 10] scale.

    Formula: 1 + 9 * (PR(v) - PR_min) / (PR_max - PR_min)
    If all nodes have the same PR, returns 5.5 for all.

    Args:
        pagerank_scores: {node_uuid: raw_pr_score}
        node_uuids: optional subset of uuids to include (uses all if None)

    Returns:
        {node_uuid: weight} in [1, 10]
    """
    if not pagerank_scores:
        return {}

    uuids = node_uuids if node_uuids else list(pagerank_scores.keys())
    scores = {uid: pagerank_scores.get(uid, 0.0) for uid in uuids}

    if not scores:
        return {}

    pr_values = list(scores.values())
    pr_min = min(pr_values)
    pr_max = max(pr_values)

    if pr_max - pr_min < 1e-12:
        return {uid: 5.5 for uid in scores}

    return {
        uid: 1.0 + 9.0 * (pr - pr_min) / (pr_max - pr_min)
        for uid, pr in scores.items()
    }


# ---------------------------------------------------------------------------
# Schema Completeness
# ---------------------------------------------------------------------------

def compute_schema_completeness(
    node_entity_types: List[str],
    ontology_entity_types: List[str],
    ontology_edge_types: List[str],
    edge_type_counts: Dict[str, int],
) -> float:
    """Schema completeness metric.

    schema_completeness = (types_with_>=2_nodes / total_entity_types) * (edge_types_with_>=1_edge / total_edge_types)

    Args:
        node_entity_types: list of entity type strings from actual nodes (one per node)
        ontology_entity_types: list of entity type names from ontology definition
        ontology_edge_types: list of edge type names from ontology
        edge_type_counts: dict of {edge_type: count}

    Returns:
        float in [0, 1]
    """
    if not ontology_entity_types or not ontology_edge_types:
        return 0.0

    # Count entity types with >= 2 nodes
    type_counts: Dict[str, int] = defaultdict(int)
    for et in node_entity_types:
        type_counts[et] += 1

    types_with_enough = sum(
        1 for et in ontology_entity_types if type_counts.get(et, 0) >= 2
    )
    entity_ratio = types_with_enough / len(ontology_entity_types)

    # Count edge types with >= 1 edge
    edges_with_any = sum(
        1 for et in ontology_edge_types if edge_type_counts.get(et, 0) >= 1
    )
    edge_ratio = edges_with_any / len(ontology_edge_types)

    return entity_ratio * edge_ratio


# ---------------------------------------------------------------------------
# Full Analytics Pipeline
# ---------------------------------------------------------------------------

def compute_full_analytics(
    nodes: List[Dict[str, Any]],
    edges: List[Dict[str, Any]],
) -> GraphAnalyticsReport:
    """Run all analytics on the graph.

    - Filters expired edges for active-only analytics
    - Uses ALL edges (including expired) for structural balance
    - Uses active edges only for community detection and centrality metrics

    Args:
        nodes: list of node dicts from Zep graph API
        edges: list of edge dicts from Zep graph API

    Returns:
        Complete GraphAnalyticsReport
    """
    report = GraphAnalyticsReport()
    report.node_count = len(nodes)
    report.edge_count = len(edges)

    if not nodes:
        return report

    # Separate active and all edges
    active_edges = [e for e in edges if not _is_edge_expired(e)]
    all_edges = edges

    # -- PageRank (active edges, directed) --
    try:
        report.pagerank = compute_pagerank(nodes, active_edges)
    except Exception as exc:
        logger.error(f"PageRank computation failed: {exc}")
        report.pagerank = {n["uuid"]: 1.0 / len(nodes) for n in nodes}

    # -- Influence Weights --
    try:
        node_uuids = [n["uuid"] for n in nodes]
        report.influence_weights = normalize_influence_weight(report.pagerank, node_uuids)
    except Exception as exc:
        logger.error(f"Influence weight normalization failed: {exc}")

    # -- Betweenness (active edges, undirected) --
    try:
        report.betweenness = compute_betweenness(nodes, active_edges)
    except Exception as exc:
        logger.error(f"Betweenness computation failed: {exc}")

    # -- Harmonic Closeness (active edges, undirected) --
    try:
        report.harmonic_closeness = compute_harmonic_closeness(nodes, active_edges)
    except Exception as exc:
        logger.error(f"Harmonic closeness computation failed: {exc}")

    # -- Bridge Score (active edges) --
    try:
        report.bridge_score = compute_bridge_score(nodes, active_edges)
    except Exception as exc:
        logger.error(f"Bridge score computation failed: {exc}")

    # -- Community Detection (active edges) --
    try:
        report.communities, report.modularity_q = detect_communities(nodes, active_edges)
    except Exception as exc:
        logger.error(f"Community detection failed: {exc}")

    # -- Cross-Link Ratio (active edges) --
    try:
        report.cross_link_ratio = compute_cross_link_ratio(active_edges, report.communities)
    except Exception as exc:
        logger.error(f"Cross-link ratio computation failed: {exc}")

    # -- Isolation Ratios (active edges) --
    try:
        report.isolation_ratios = compute_isolation_ratios(active_edges, report.communities)
    except Exception as exc:
        logger.error(f"Isolation ratios computation failed: {exc}")

    # -- Echo Chambers (communities with isolation > 0.75) --
    try:
        report.echo_chambers = [
            cid for cid, ratio in report.isolation_ratios.items() if ratio > 0.75
        ]
    except Exception as exc:
        logger.error(f"Echo chamber detection failed: {exc}")

    # -- Structural Balance (ALL edges including expired) --
    try:
        balance_result = compute_structural_balance(nodes, all_edges)
        report.imbalance_score = balance_result["imbalance_score"]
    except Exception as exc:
        logger.error(f"Structural balance computation failed: {exc}")

    return report
