"""Validator & policy engine: decides auto, ask_user, or block, and logs to audit_log."""

from dataclasses import dataclass, field
from typing import Literal, Optional

from app.db.repository import Repository
from app.models.schemas import ExtractedOpportunity, Opportunity, OpportunityStatus
from app.services.shield import ShieldResult, mask_pii

PolicyAction = Literal["auto", "ask_user", "block"]
CONFIDENCE_THRESHOLD = 0.70


@dataclass
class PolicyDecision:
    action: PolicyAction
    reason: str
    questions: list[str] = field(default_factory=list)


def evaluate_policy(
    extracted: Optional[ExtractedOpportunity],
    shield: ShieldResult,
    matches: list[Opportunity],
    is_new_capture: bool = True,
    repo: Optional[Repository] = None,
    actor: str = "validator",
    raw_summary: str = "",
) -> PolicyDecision:
    """Apply safety rules to decide whether to auto-apply, ask the user, or block."""
    decision: PolicyDecision

    if shield.is_flagged:
        decision = PolicyDecision(
            action="block",
            reason=f"Hidden instruction detected: {', '.join(shield.reasons)}",
        )
    elif extracted is None:
        decision = PolicyDecision(
            action="ask_user",
            reason="Extraction failed or returned invalid output",
            questions=["I could not extract clear details. Please reply with company, role, and status."],
        )
    elif not extracted.is_relevant:
        decision = PolicyDecision(
            action="block",
            reason="Input classified as spam or unrelated",
        )
    else:
        questions: list[str] = []
        reasons: list[str] = []

        if not extracted.company.strip():
            reasons.append("missing company name")
            questions.append("Which company or event is this for?")

        if extracted.confidence < CONFIDENCE_THRESHOLD:
            reasons.append(f"low confidence ({extracted.confidence:.2f})")
            questions.append("Data confidence is low. Please confirm if these details are accurate.")

        if extracted.status == OpportunityStatus.REJECTED:
            reasons.append("status is Rejected")
            questions.append(
                f"Confirm marking {extracted.company or 'this opportunity'} ({extracted.role or 'role'}) as Rejected?"
            )

        if extracted.status in {OpportunityStatus.ROUND_SCHEDULED, OpportunityStatus.SHORTLISTED} and not extracted.due_at.strip():
            reasons.append("missing date/time")
            questions.append("No date/time was found. Please share the deadline or round date (or reply 'skip').")

        if not is_new_capture and len(matches) != 1:
            reasons.append(f"ambiguous match count ({len(matches)})")
            questions.append(
                f"Found {len(matches)} matching opportunities for {extracted.company}. Which one should I update?"
            )

        if is_new_capture and "new capture" not in reasons:
            reasons.append("new capture requires user confirmation")
            if not questions:
                questions.append("Confirm saving this new opportunity?")

        if reasons:
            decision = PolicyDecision(
                action="ask_user",
                reason="; ".join(reasons),
                questions=questions,
            )
        else:
            decision = PolicyDecision(
                action="auto",
                reason="Clear, high-confidence update matching a single opportunity",
            )

    if repo is not None:
        summary_source = raw_summary or (
            f"{extracted.company} - {extracted.role} ({extracted.status.value})" if extracted else "unparsed input"
        )
        repo.log_audit(
            actor=actor,
            action="evaluate_policy",
            input_summary=mask_pii(summary_source)[:200],
            decision=decision.action,
            reason=decision.reason,
            result="logged",
        )

    return decision
