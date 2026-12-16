"""LangGraph StateGraph construction and compilation for TrustTrace investigations."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from functools import partial

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph

from trusttrace.agent.nodes import InvestigationNodes
from trusttrace.agent.providers.base import ModelProvider
from trusttrace.agent.routing import (
    route_after_decision,
    route_after_parse,
    route_after_plan,
    route_after_tool_execution,
    route_after_verification,
)
from trusttrace.agent.state import InvestigationGraphState
from trusttrace.agent.tools.registry import ToolRegistry
from trusttrace.config.constants import DEFAULT_MAX_REPLANS, DEFAULT_MAX_TOOL_CALLS
from trusttrace.infrastructure.database.repositories.approval_repository import ApprovalRepository
from trusttrace.services.decision_engine import DecisionEngine
from trusttrace.services.evidence_verifier import EvidenceVerifier
from trusttrace.services.policy_engine import PolicyEngine
from trusttrace.services.report_generator import ReportGenerator


def build_investigation_graph(
    *,
    provider: ModelProvider,
    tool_registry: ToolRegistry,
    evidence_verifier: EvidenceVerifier,
    policy_engine: PolicyEngine,
    decision_engine: DecisionEngine | None = None,
    report_generator: ReportGenerator | None = None,
    max_tool_calls: int = DEFAULT_MAX_TOOL_CALLS,
    max_replans: int = DEFAULT_MAX_REPLANS,
    persist_audit: bool = False,
    persist_evidence: bool = False,
    interrupt_on_approval: bool = False,
    approval_repo: ApprovalRepository | None = None,
    clock: Callable[[], datetime] | None = None,
) -> StateGraph[InvestigationGraphState]:
    """Build the uncompiled TrustTrace bounded single-agent LangGraph workflow."""
    nodes = InvestigationNodes(
        provider=provider,
        tool_registry=tool_registry,
        evidence_verifier=evidence_verifier,
        policy_engine=policy_engine,
        decision_engine=decision_engine or DecisionEngine(),
        report_generator=report_generator or ReportGenerator(clock=clock),
        max_tool_calls=max_tool_calls,
        max_replans=max_replans,
        persist_audit=persist_audit,
        persist_evidence=persist_evidence,
        interrupt_on_approval=interrupt_on_approval,
        approval_repo=approval_repo,
        clock=clock,
    )

    builder: StateGraph[InvestigationGraphState] = StateGraph(InvestigationGraphState)
    builder.add_node("parse_request", nodes.parse_request)
    builder.add_node("planner", nodes.planner)
    builder.add_node("execute_tools", nodes.execute_tools)
    builder.add_node("evidence_verifier", nodes.evidence_verifier)
    builder.add_node("policy_evaluator", nodes.policy_evaluator)
    builder.add_node("decision_generator", nodes.decision_generator)
    builder.add_node("approval_gate", nodes.approval_gate)
    builder.add_node("report_generator", nodes.report_generator)

    builder.add_edge(START, "parse_request")
    builder.add_conditional_edges(
        "parse_request",
        route_after_parse,
        {
            "planner": "planner",
            "report_generator": "report_generator",
        },
    )
    builder.add_conditional_edges(
        "planner",
        route_after_plan,
        {
            "execute_tools": "execute_tools",
            "evidence_verifier": "evidence_verifier",
            "report_generator": "report_generator",
        },
    )
    builder.add_conditional_edges(
        "execute_tools",
        partial(route_after_tool_execution, max_tool_calls=max_tool_calls),
        {
            "execute_tools": "execute_tools",
            "evidence_verifier": "evidence_verifier",
        },
    )
    builder.add_conditional_edges(
        "evidence_verifier",
        partial(
            route_after_verification,
            max_tool_calls=max_tool_calls,
            max_replans=max_replans,
        ),
        {
            "planner": "planner",
            "policy_evaluator": "policy_evaluator",
            "report_generator": "report_generator",
        },
    )
    builder.add_edge("policy_evaluator", "decision_generator")
    builder.add_conditional_edges(
        "decision_generator",
        route_after_decision,
        {
            "approval_gate": "approval_gate",
            "report_generator": "report_generator",
        },
    )
    builder.add_edge("approval_gate", "report_generator")
    builder.add_edge("report_generator", END)

    return builder


def compile_investigation_graph(
    *,
    provider: ModelProvider,
    tool_registry: ToolRegistry,
    evidence_verifier: EvidenceVerifier,
    policy_engine: PolicyEngine,
    decision_engine: DecisionEngine | None = None,
    report_generator: ReportGenerator | None = None,
    checkpointer: BaseCheckpointSaver | None = None,
    max_tool_calls: int = DEFAULT_MAX_TOOL_CALLS,
    max_replans: int = DEFAULT_MAX_REPLANS,
    persist_audit: bool = False,
    persist_evidence: bool = False,
    interrupt_on_approval: bool = False,
    approval_repo: ApprovalRepository | None = None,
    clock: Callable[[], datetime] | None = None,
) -> CompiledStateGraph:
    """Build and compile the TrustTrace investigation graph with optional checkpointer injection."""
    builder = build_investigation_graph(
        provider=provider,
        tool_registry=tool_registry,
        evidence_verifier=evidence_verifier,
        policy_engine=policy_engine,
        decision_engine=decision_engine,
        report_generator=report_generator,
        max_tool_calls=max_tool_calls,
        max_replans=max_replans,
        persist_audit=persist_audit,
        persist_evidence=persist_evidence,
        interrupt_on_approval=interrupt_on_approval,
        approval_repo=approval_repo,
        clock=clock,
    )
    return builder.compile(checkpointer=checkpointer)
