"""
Ontology Quality Control Service
Implements the 7-item QC checklist from Doc 07 section 4.2
"""

import re
import logging
from typing import Dict, List, Any, Optional
from dataclasses import dataclass, field


logger = logging.getLogger(__name__)

RESERVED_ATTRIBUTE_NAMES = {'name', 'uuid', 'group_id', 'created_at', 'summary', 'user_id'}

PASCAL_CASE_REGEX = re.compile(r'^[A-Z][a-zA-Z0-9]*$')
UPPER_SNAKE_REGEX = re.compile(r'^[A-Z][A-Z0-9_]*$')


@dataclass
class OntologyQCReport:
    """7-item ontology QC checklist report"""
    checks: Dict[str, bool] = field(default_factory=dict)
    schema_completeness: Optional[float] = None   # null until graph is built
    subsumption_coherence: float = 0.0
    passed: bool = False
    warnings: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "checks": self.checks,
            "schema_completeness": self.schema_completeness,
            "subsumption_coherence": self.subsumption_coherence,
            "passed": self.passed,
            "warnings": self.warnings,
        }


def run_ontology_qc_checklist(
    ontology: Dict[str, Any],
    nodes: Optional[List[Dict[str, Any]]] = None,
    edges: Optional[List[Dict[str, Any]]] = None,
) -> OntologyQCReport:
    """
    Run the 7-item QC checklist against an ontology definition.

    Args:
        ontology: The ontology dict with ``entity_types`` and ``edge_types``.
        nodes: Optional list of node dicts from the built graph.
        edges: Optional list of edge dicts from the built graph.

    Returns:
        An ``OntologyQCReport`` with all check results.
    """
    report = OntologyQCReport()

    entity_types: List[Dict[str, Any]] = ontology.get("entity_types", [])
    edge_types: List[Dict[str, Any]] = ontology.get("edge_types", [])

    entity_type_names: List[str] = [e.get("name", "") for e in entity_types]
    edge_type_names: List[str] = [e.get("name", "") for e in edge_types]

    entity_name_set = set(entity_type_names)

    # --- Check 1: entity_count ---
    report.checks["entity_count"] = len(entity_types) == 10
    if not report.checks["entity_count"]:
        report.warnings.append(
            f"entity_count: expected exactly 10 entity types, got {len(entity_types)}"
        )

    # --- Check 2: fallback_positions ---
    if len(entity_type_names) >= 2:
        report.checks["fallback_positions"] = (
            entity_type_names[-2] == "Person" and entity_type_names[-1] == "Organization"
        )
    else:
        report.checks["fallback_positions"] = False
    if not report.checks["fallback_positions"]:
        last_two = entity_type_names[-2:] if len(entity_type_names) >= 2 else entity_type_names
        report.warnings.append(
            f"fallback_positions: last 2 entity types must be ['Person', 'Organization'], "
            f"got {last_two}"
        )

    # --- Check 3: edge_count ---
    edge_count = len(edge_types)
    report.checks["edge_count"] = 6 <= edge_count <= 10
    if not report.checks["edge_count"]:
        report.warnings.append(
            f"edge_count: expected 6-10 edge types, got {edge_count}"
        )

    # --- Check 4: actancy_valid ---
    all_have_source_targets = all(
        len(e.get("source_targets", [])) >= 1 for e in edge_types
    )
    report.checks["actancy_valid"] = all_have_source_targets
    if not report.checks["actancy_valid"]:
        empty_edges = [
            e.get("name", "<unnamed>")
            for e in edge_types
            if len(e.get("source_targets", [])) < 1
        ]
        report.warnings.append(
            f"actancy_valid: edge types missing source_targets: {empty_edges}"
        )

    # --- Check 5: source_targets_defined ---
    undefined_refs: List[str] = []
    for edge in edge_types:
        for st in edge.get("source_targets", []):
            source = st.get("source", "")
            target = st.get("target", "")
            if source and source not in entity_name_set:
                undefined_refs.append(f"{edge.get('name', '?')}.source={source}")
            if target and target not in entity_name_set:
                undefined_refs.append(f"{edge.get('name', '?')}.target={target}")
    report.checks["source_targets_defined"] = len(undefined_refs) == 0
    if not report.checks["source_targets_defined"]:
        report.warnings.append(
            f"source_targets_defined: references to undefined entity types: {undefined_refs}"
        )

    # --- Check 6: no_reserved_names ---
    reserved_violations: List[str] = []
    for entity in entity_types:
        for attr in entity.get("attributes", []):
            attr_name = attr.get("name", "")
            if attr_name in RESERVED_ATTRIBUTE_NAMES:
                reserved_violations.append(
                    f"{entity.get('name', '?')}.{attr_name}"
                )
    for edge in edge_types:
        for attr in edge.get("attributes", []):
            attr_name = attr.get("name", "")
            if attr_name in RESERVED_ATTRIBUTE_NAMES:
                reserved_violations.append(
                    f"{edge.get('name', '?')}.{attr_name}"
                )
    report.checks["no_reserved_names"] = len(reserved_violations) == 0
    if not report.checks["no_reserved_names"]:
        report.warnings.append(
            f"no_reserved_names: attributes using reserved names: {reserved_violations}"
        )

    # --- Check 7: naming_conventions ---
    bad_entity_names = [
        n for n in entity_type_names if n and not PASCAL_CASE_REGEX.match(n)
    ]
    bad_edge_names = [
        n for n in edge_type_names if n and not UPPER_SNAKE_REGEX.match(n)
    ]
    report.checks["naming_conventions"] = (
        len(bad_entity_names) == 0 and len(bad_edge_names) == 0
    )
    if not report.checks["naming_conventions"]:
        parts = []
        if bad_entity_names:
            parts.append(f"non-PascalCase entity types: {bad_entity_names}")
        if bad_edge_names:
            parts.append(f"non-UPPER_SNAKE_CASE edge types: {bad_edge_names}")
        report.warnings.append(f"naming_conventions: {'; '.join(parts)}")

    # --- Schema completeness ---
    if nodes is not None and edges is not None:
        _compute_schema_completeness(report, entity_type_names, edge_type_names, nodes, edges)
    else:
        report.schema_completeness = None

    # --- Subsumption coherence ---
    report.subsumption_coherence = _compute_subsumption_coherence(entity_types)

    # --- Overall pass ---
    report.passed = all(report.checks.values())

    # --- Schema completeness warning ---
    if report.schema_completeness is not None and report.schema_completeness < 0.70:
        report.warnings.append(
            f"schema_completeness is low: {report.schema_completeness:.2f} (threshold: 0.70)"
        )

    return report


def _compute_schema_completeness(
    report: OntologyQCReport,
    entity_type_names: List[str],
    edge_type_names: List[str],
    nodes: List[Dict[str, Any]],
    edges: List[Dict[str, Any]],
) -> None:
    """Compute schema completeness from actual graph data."""
    num_entity_types = len(entity_type_names)
    num_edge_types = len(edge_type_names)

    if num_entity_types == 0 or num_edge_types == 0:
        report.schema_completeness = 0.0
        return

    # Count entity types that appear >= 2 times in nodes
    node_type_counts: Dict[str, int] = {}
    for node in nodes:
        # Try common field names for node type
        node_type = (
            node.get("type")
            or node.get("entity_type")
            or node.get("label")
            or ""
        )
        if node_type:
            node_type_counts[node_type] = node_type_counts.get(node_type, 0) + 1

    types_with_2plus = sum(
        1 for name in entity_type_names if node_type_counts.get(name, 0) >= 2
    )

    # Count edge types that appear >= 1 time in edges
    edge_type_counts: Dict[str, int] = {}
    for edge in edges:
        edge_type = (
            edge.get("type")
            or edge.get("edge_type")
            or edge.get("relation")
            or ""
        )
        if edge_type:
            edge_type_counts[edge_type] = edge_type_counts.get(edge_type, 0) + 1

    edge_types_with_1plus = sum(
        1 for name in edge_type_names if edge_type_counts.get(name, 0) >= 1
    )

    entity_ratio = types_with_2plus / num_entity_types
    edge_ratio = edge_types_with_1plus / num_edge_types
    report.schema_completeness = entity_ratio * edge_ratio


def _compute_subsumption_coherence(entity_types: List[Dict[str, Any]]) -> float:
    """
    Compute subsumption coherence: fraction of non-fallback entity types that
    have a meaningful description (non-empty and length > 20 characters).
    Simplified from Doc 02 section 5.
    """
    fallback_names = {"Person", "Organization"}
    non_fallback = [e for e in entity_types if e.get("name") not in fallback_names]

    if not non_fallback:
        return 1.0  # No non-fallback types means vacuously coherent

    coherent_count = sum(
        1
        for e in non_fallback
        if e.get("description") and len(e["description"].strip()) > 20
    )
    return coherent_count / len(non_fallback)


def generate_qc_fix_instructions(qc_report: OntologyQCReport) -> str:
    """
    Generate correction instructions for the LLM when QC fails.

    Args:
        qc_report: The failed QC report.

    Returns:
        A string of correction instructions in Chinese for the LLM.
    """
    instructions: List[str] = []

    checks = qc_report.checks

    if not checks.get("entity_count", True):
        instructions.append(
            "- entity_types 数量必须正好是 10 个。请增加或减少实体类型使其正好为 10 个。"
        )

    if not checks.get("fallback_positions", True):
        instructions.append(
            '- entity_types 列表的最后两个必须依次是 "Person" 和 "Organization"（兜底类型）。'
            "请将它们移至列表末尾，确保倒数第二个是 Person，最后一个是 Organization。"
        )

    if not checks.get("edge_count", True):
        instructions.append(
            "- edge_types 数量必须在 6 到 10 之间。请调整关系类型数量。"
        )

    if not checks.get("actancy_valid", True):
        instructions.append(
            "- 每个 edge_type 必须至少有一个 source_targets 条目。"
            "请为缺少 source_targets 的边类型添加至少一组 source/target。"
        )

    if not checks.get("source_targets_defined", True):
        instructions.append(
            "- source_targets 中引用的所有 source 和 target 名称必须存在于 entity_types 中。"
            "请检查并修正不存在的引用。"
        )

    if not checks.get("no_reserved_names", True):
        reserved_list = ", ".join(sorted(RESERVED_ATTRIBUTE_NAMES))
        instructions.append(
            f"- 属性名不能使用以下保留名称：{reserved_list}。"
            "请将 name 改为 full_name，将其他保留名称替换为合适的替代名。"
        )

    if not checks.get("naming_conventions", True):
        instructions.append(
            "- 实体类型名称必须使用 PascalCase（如 MediaOutlet），"
            "边类型名称必须使用 UPPER_SNAKE_CASE（如 WORKS_FOR）。请修正命名格式。"
        )

    if not instructions:
        return "所有检查已通过，无需修正。"

    header = "以下是需要修正的问题：\n"
    return header + "\n".join(instructions)
