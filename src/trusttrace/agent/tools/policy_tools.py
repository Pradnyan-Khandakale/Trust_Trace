"""Read-only procurement policy retrieval tool (API.md §7.4)."""

from __future__ import annotations

from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, field_validator

from trusttrace.domain.enums import (
    ErrorCode,
    EvidenceSourceType,
    EvidenceVerificationStatus,
    PolicyStatus,
    ToolName,
)
from trusttrace.domain.models.evidence import EvidenceRecord, ToolOutput
from trusttrace.infrastructure.database.repositories.policy_repository import PolicyRepository
from trusttrace.utils.identifiers import generate_uuid


class SearchPolicyArgs(BaseModel):
    """Validated input schema for search_policy."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    topic: str = ""

    @field_validator("topic", mode="before")
    @classmethod
    def _validate_topic(cls, value: object) -> str:
        if value is None:
            return ""
        if not isinstance(value, str):
            raise ValueError("topic must be a string.")
        stripped = value.strip()
        if len(stripped) > 200:
            raise ValueError("topic exceeds maximum length of 200 characters.")
        return stripped


def search_policy(
    args: SearchPolicyArgs,
    *,
    policy_repo: PolicyRepository,
    run_id: str,
    related_step: str,
    retrieved_at: datetime,
    as_of_date: date | None = None,
) -> tuple[ToolOutput, list[EvidenceRecord]]:
    """Retrieve active applicable procurement policies as untrusted structured evidence."""
    effective_as_of = as_of_date or retrieved_at.date()
    policies = policy_repo.search_policies(
        topic=args.topic or None,
        status=PolicyStatus.ACTIVE,
        as_of_date=effective_as_of,
    )
    if not policies:
        return (
            ToolOutput(
                tool_name=ToolName.SEARCH_POLICY,
                success=False,
                record_found=False,
                summary={"topic": args.topic, "policy_count": 0},
                error_code=ErrorCode.RECORD_NOT_FOUND,
                error_message="No active applicable procurement policies found.",
            ),
            [],
        )

    evidence_records: list[EvidenceRecord] = []
    policy_refs: list[str] = []
    for policy in policies:
        snapshot = {
            "policy_record_id": policy.policy_record_id,
            "policy_id": policy.policy_id,
            "policy_name": policy.policy_name,
            "policy_version": policy.policy_version,
            "policy_text": policy.policy_text,
            "effective_date": policy.effective_date.isoformat(),
            "status": policy.status.value,
        }
        policy_refs.append(f"{policy.policy_id} v{policy.policy_version}")
        evidence_records.append(
            EvidenceRecord(
                evidence_id=generate_uuid(),
                run_id=run_id,
                source_type=EvidenceSourceType.POLICY,
                source_id=policy.policy_record_id,
                content_snapshot=snapshot,
                related_step=related_step,
                tool_name=ToolName.SEARCH_POLICY,
                verification_status=EvidenceVerificationStatus.UNVERIFIED,
                retrieved_at=retrieved_at,
            )
        )

    return (
        ToolOutput(
            tool_name=ToolName.SEARCH_POLICY,
            success=True,
            record_found=True,
            summary={
                "topic": args.topic,
                "policy_count": len(policies),
                "policy_refs": policy_refs,
            },
        ),
        evidence_records,
    )
