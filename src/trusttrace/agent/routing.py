"""Conditional routing functions for the bounded LangGraph investigation workflow."""

from __future__ import annotations

from typing import Literal

from trusttrace.agent.state import InvestigationGraphState


def route_after_parse(
    state: InvestigationGraphState,
) -> Literal["planner", "report_generator"]:
    """Route to planner unless request parsing failed fatally."""
    if state.get("fatal_error"):
        return "report_generator"
    return "planner"


def route_after_plan(
    state: InvestigationGraphState,
) -> Literal["execute_tools", "evidence_verifier", "report_generator"]:
    """Route validated plans to tool execution, or handle planning failures / empty plans."""
    if state.get("fatal_error"):
        return "report_generator"
    plan = state.get("investigation_plan")
    if plan is None or not plan.steps:
        return "evidence_verifier"
    return "execute_tools"


def route_after_tool_execution(
    state: InvestigationGraphState,
    *,
    max_tool_calls: int,
) -> Literal["execute_tools", "evidence_verifier"]:
    """Continue executing pending plan steps until done or tool-call budget exhausted."""
    if state.get("tool_call_count", 0) >= max_tool_calls:
        return "evidence_verifier"

    plan = state.get("investigation_plan")
    completed = set(state.get("completed_steps", []))
    if plan is not None:
        for step in plan.steps:
            if step.step_id not in completed:
                return "execute_tools"

    return "evidence_verifier"


def route_after_verification(
    state: InvestigationGraphState,
    *,
    max_tool_calls: int,
    max_replans: int,
) -> Literal["planner", "policy_evaluator", "report_generator"]:
    """Route to bounded replan on missing evidence if budget allows, else policy evaluation."""
    if state.get("fatal_error"):
        return "report_generator"

    verification = state.get("verification_result")
    if (
        verification is not None
        and not verification.all_mandatory_present
        and not verification.has_conflicts
        and not state.get("lookup_failed", False)
        and state.get("replan_count", 0) < max_replans
        and state.get("tool_call_count", 0) < max_tool_calls
    ):
        return "planner"

    return "policy_evaluator"


def route_after_decision(
    state: InvestigationGraphState,
) -> Literal["approval_gate", "report_generator"]:
    """Route through approval_gate if a case-note write was requested, else report_generator."""
    if state.get("approval_requested"):
        return "approval_gate"
    return "report_generator"
