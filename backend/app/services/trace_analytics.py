"""
Simulation Trace Analytics
Computes action distribution, cascade chains, Gini coefficient, and temporal trends.
Doc 08 section 7 specification.
"""

import logging
from typing import Dict, List, Any, Optional
from dataclasses import dataclass, field
from collections import defaultdict

logger = logging.getLogger(__name__)


@dataclass
class CascadeChain:
    """A detected cascade chain from the simulation"""
    root_action_id: str
    root_agent_name: str
    depth: int
    fan_out: int  # total number of responses
    participants: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "root_action_id": self.root_action_id,
            "root_agent_name": self.root_agent_name,
            "depth": self.depth,
            "fan_out": self.fan_out,
            "participants": self.participants,
        }


@dataclass
class TraceAnalyticsReport:
    """Complete simulation trace analytics report"""
    action_distribution: Dict[str, Any] = field(default_factory=dict)
    gini_coefficient: float = 0.0
    cascade_chains: List[CascadeChain] = field(default_factory=list)
    edge_type_trends: Dict[str, str] = field(default_factory=dict)
    total_actions: int = 0
    unique_agents: int = 0
    dominant_action: str = ""
    opposes_trend: str = "stable"

    def to_dict(self) -> Dict[str, Any]:
        return {
            "action_distribution": self.action_distribution,
            "gini_coefficient": self.gini_coefficient,
            "gini_interpretation": self._interpret_gini(),
            "cascade_chains": [c.to_dict() for c in self.cascade_chains[:5]],
            "edge_type_trends": self.edge_type_trends,
            "total_actions": self.total_actions,
            "unique_agents": self.unique_agents,
            "dominant_action": self.dominant_action,
            "opposes_trend": self.opposes_trend,
        }

    def _interpret_gini(self) -> str:
        if self.gini_coefficient < 0.3:
            return "equal"
        elif self.gini_coefficient < 0.5:
            return "normal"
        elif self.gini_coefficient < 0.7:
            return "concentrated"
        else:
            return "dominated"


def _get_action_type(action: Any) -> str:
    """Extract action type from an action object (dict or dataclass)."""
    if isinstance(action, dict):
        return action.get("action_type", "unknown")
    return getattr(action, "action_type", "unknown")


def _get_agent_id(action: Any) -> str:
    """Extract agent identifier from an action object."""
    if isinstance(action, dict):
        return str(
            action.get("agent_id")
            or action.get("user_id")
            or action.get("agent_name")
            or "unknown"
        )
    # Dataclass / object with attributes
    agent_id = getattr(action, "agent_id", None)
    if agent_id is not None:
        return str(agent_id)
    return str(getattr(action, "agent_name", "unknown"))


def _get_agent_name(action: Any) -> str:
    """Extract agent display name from an action object."""
    if isinstance(action, dict):
        return str(action.get("agent_name", action.get("agent_id", "unknown")))
    return str(getattr(action, "agent_name", getattr(action, "agent_id", "unknown")))


def _get_round_num(action: Any) -> int:
    """Extract round number from an action object."""
    if isinstance(action, dict):
        return int(action.get("round_num", 0))
    return int(getattr(action, "round_num", 0))


def _get_parent_ref(action: Any) -> Optional[str]:
    """Extract parent action reference, if any."""
    if isinstance(action, dict):
        return (
            action.get("parent_action_id")
            or action.get("in_reply_to")
            or action.get("reply_to")
            or None
        )
    for attr in ("parent_action_id", "in_reply_to", "reply_to"):
        val = getattr(action, attr, None)
        if val is not None:
            return str(val)
    return None


def _get_action_id(action: Any, index: int) -> str:
    """Extract or synthesize an action id."""
    if isinstance(action, dict):
        aid = action.get("action_id") or action.get("id")
        if aid is not None:
            return str(aid)
    else:
        aid = getattr(action, "action_id", None) or getattr(action, "id", None)
        if aid is not None:
            return str(aid)
    # Fallback: use index as synthetic id
    return f"action_{index}"


def compute_action_distribution(actions: List[Any]) -> Dict[str, Any]:
    """
    Compute action type distribution from a list of actions.

    Args:
        actions: List of action dicts or objects, each having ``action_type``.

    Returns:
        Dict with ``counts``, ``percentages``, and ``total``.
    """
    if not actions:
        return {"counts": {}, "percentages": {}, "total": 0}

    counts: Dict[str, int] = defaultdict(int)
    for action in actions:
        action_type = _get_action_type(action)
        counts[action_type] += 1

    total = sum(counts.values())
    percentages = {
        k: round(v / total * 100, 2) if total > 0 else 0.0
        for k, v in counts.items()
    }

    return {
        "counts": dict(counts),
        "percentages": percentages,
        "total": total,
    }


def detect_cascade_chains(actions: List[Any], top_n: int = 10) -> List[CascadeChain]:
    """
    Detect cascade chains in the action list by following parent references.

    A cascade chain is a tree rooted at an action with no parent.
    Trees are ranked by fan_out (total descendants) descending.

    Args:
        actions: List of action dicts or objects.
        top_n: Maximum number of chains to return.

    Returns:
        List of ``CascadeChain`` sorted by fan_out descending.
    """
    if not actions:
        return []

    # Index actions by their id
    id_to_action: Dict[str, Any] = {}
    children_map: Dict[str, List[str]] = defaultdict(list)
    has_parent: set = set()

    for idx, action in enumerate(actions):
        action_id = _get_action_id(action, idx)
        id_to_action[action_id] = action
        parent_ref = _get_parent_ref(action)
        if parent_ref is not None and parent_ref != "":
            children_map[parent_ref].append(action_id)
            has_parent.add(action_id)

    # If no parent references exist in the data at all, return empty
    if not has_parent:
        return []

    # Find roots (actions that are parents but have no parent themselves,
    # or actions without a parent ref that have children)
    root_ids = [
        aid for aid in id_to_action
        if aid not in has_parent and aid in children_map
    ]

    # Also include actions referenced as parents but not in our action set
    # (they won't have metadata, but we can still track the chain)
    all_referenced_parents = set(children_map.keys())
    orphan_roots = all_referenced_parents - set(id_to_action.keys())

    chains: List[CascadeChain] = []

    for root_id in root_ids:
        depth, fan_out, participants = _traverse_tree(
            root_id, children_map, id_to_action
        )
        root_action = id_to_action.get(root_id)
        chains.append(
            CascadeChain(
                root_action_id=root_id,
                root_agent_name=_get_agent_name(root_action) if root_action else "unknown",
                depth=depth,
                fan_out=fan_out,
                participants=participants,
            )
        )

    # For orphan roots (referenced as parent but not in the action list)
    for root_id in orphan_roots:
        depth, fan_out, participants = _traverse_tree(
            root_id, children_map, id_to_action
        )
        chains.append(
            CascadeChain(
                root_action_id=root_id,
                root_agent_name="unknown",
                depth=depth,
                fan_out=fan_out,
                participants=participants,
            )
        )

    chains.sort(key=lambda c: c.fan_out, reverse=True)
    return chains[:top_n]


def _traverse_tree(
    root_id: str,
    children_map: Dict[str, List[str]],
    id_to_action: Dict[str, Any],
) -> tuple:
    """
    BFS traversal to compute depth, fan_out, and participant names.

    Returns:
        (depth, fan_out, participants)
    """
    visited: set = set()
    queue: List[tuple] = [(root_id, 0)]  # (action_id, current_depth)
    max_depth = 0
    participants: List[str] = []

    while queue:
        current_id, current_depth = queue.pop(0)
        if current_id in visited:
            continue
        visited.add(current_id)

        if current_depth > max_depth:
            max_depth = current_depth

        action = id_to_action.get(current_id)
        if action is not None:
            agent_name = _get_agent_name(action)
            if agent_name not in participants:
                participants.append(agent_name)

        for child_id in children_map.get(current_id, []):
            if child_id not in visited:
                queue.append((child_id, current_depth + 1))

    # fan_out = total descendants (excluding root)
    fan_out = max(len(visited) - 1, 0)
    return max_depth, fan_out, participants


def compute_gini_coefficient(actions: List[Any]) -> float:
    """
    Compute the Gini coefficient of action counts per agent.

    A Gini of 0 means perfect equality (every agent has the same number of
    actions), while 1 means maximum inequality.

    Uses the standard formula based on sorted values:
        Gini = (2 * sum(i * y_i)) / (N * sum(y_i)) - (N + 1) / N
    where y_i are sorted ascending and i is 1-indexed rank.

    Args:
        actions: List of action dicts or objects.

    Returns:
        Gini coefficient in [0, 1].
    """
    if not actions:
        return 0.0

    # Count actions per agent
    agent_counts: Dict[str, int] = defaultdict(int)
    for action in actions:
        agent_id = _get_agent_id(action)
        agent_counts[agent_id] += 1

    counts = sorted(agent_counts.values())
    n = len(counts)

    if n <= 1:
        return 0.0

    total = sum(counts)
    if total == 0:
        return 0.0

    # Gini = (2 * sum(rank_i * count_i)) / (N * sum(count_i)) - (N+1)/N
    weighted_sum = sum((i + 1) * count for i, count in enumerate(counts))
    gini = (2.0 * weighted_sum) / (n * total) - (n + 1) / n

    # Clamp to [0, 1] to handle floating-point edge cases
    return max(0.0, min(1.0, gini))


def compute_edge_type_trends(
    actions: List[Any],
    time_windows: int = 3,
) -> Dict[str, str]:
    """
    Compute temporal trends for each action type across time windows.

    Actions are split into ``time_windows`` equal windows by round_num.
    For each action type, compare the first half to the second half:
    - "rising":  second-half count > 1.2x first-half count
    - "falling": second-half count < 0.8x first-half count
    - "stable":  otherwise

    Args:
        actions: List of action dicts or objects.
        time_windows: Number of time windows to divide into.

    Returns:
        Dict mapping action_type to trend string.
    """
    if not actions:
        return {}

    # Determine round range
    rounds = [_get_round_num(a) for a in actions]
    min_round = min(rounds)
    max_round = max(rounds)
    round_span = max_round - min_round

    if round_span == 0:
        # All actions in the same round -- everything is stable
        action_types = {_get_action_type(a) for a in actions}
        return {at: "stable" for at in action_types}

    # Split into windows
    window_size = round_span / time_windows

    # Assign each action to a window index
    window_counts: Dict[str, List[int]] = defaultdict(lambda: [0] * time_windows)
    for action in actions:
        r = _get_round_num(action)
        # Calculate window index (clamp to valid range)
        w_idx = int((r - min_round) / window_size)
        w_idx = min(w_idx, time_windows - 1)
        action_type = _get_action_type(action)
        window_counts[action_type][w_idx] += 1

    # Compute trends: first half vs second half
    first_half_end = time_windows // 2
    if first_half_end == 0:
        first_half_end = 1

    trends: Dict[str, str] = {}
    for action_type, counts in window_counts.items():
        first_half_total = sum(counts[:first_half_end])
        second_half_total = sum(counts[first_half_end:])

        if first_half_total == 0:
            # If no actions in first half but some in second, that's rising
            trends[action_type] = "rising" if second_half_total > 0 else "stable"
        elif second_half_total > 1.2 * first_half_total:
            trends[action_type] = "rising"
        elif second_half_total < 0.8 * first_half_total:
            trends[action_type] = "falling"
        else:
            trends[action_type] = "stable"

    return trends


def compute_trace_analytics(actions: List[Any]) -> TraceAnalyticsReport:
    """
    Compute the full trace analytics report from simulation actions.

    Handles empty action lists gracefully.

    Args:
        actions: List of action dicts or AgentAction objects.

    Returns:
        A ``TraceAnalyticsReport`` with all computed metrics.
    """
    report = TraceAnalyticsReport()

    if not actions:
        return report

    # Action distribution
    distribution = compute_action_distribution(actions)
    report.action_distribution = distribution
    report.total_actions = distribution.get("total", 0)

    # Dominant action
    counts = distribution.get("counts", {})
    if counts:
        report.dominant_action = max(counts, key=counts.get)  # type: ignore[arg-type]

    # Unique agents
    agent_ids = {_get_agent_id(a) for a in actions}
    report.unique_agents = len(agent_ids)

    # Gini coefficient
    report.gini_coefficient = compute_gini_coefficient(actions)

    # Cascade chains
    report.cascade_chains = detect_cascade_chains(actions)

    # Edge type trends
    report.edge_type_trends = compute_edge_type_trends(actions)

    # OPPOSES trend
    opposes_keys = [
        k for k in report.edge_type_trends
        if "OPPOSES" in k.upper() or "OPPOSE" in k.upper()
    ]
    if opposes_keys:
        report.opposes_trend = report.edge_type_trends[opposes_keys[0]]
    else:
        report.opposes_trend = "stable"

    return report
