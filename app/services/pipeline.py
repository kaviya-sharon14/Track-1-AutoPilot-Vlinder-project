"""Shared capture, confirmation, and lookup pipeline for ApplyPilot."""

import json
from dataclasses import dataclass
from typing import Callable, Optional

from app.db.repository import Repository
from app.models.schemas import (
    ExtractedOpportunity,
    Opportunity,
    OpportunityCreate,
    OpportunityStatus,
    OpportunityType,
)
from app.services.extractor import LLMClient, extract_from_screenshot_file, extract_opportunity
from app.services.shield import mask_pii, scan_untrusted_input
from app.services.validator import evaluate_policy


@dataclass
class CaptureOutcome:
    status: str  # "blocked" | "pending_confirmation" | "saved"
    message: str
    question_id: Optional[int] = None
    opportunity: Optional[Opportunity] = None


def format_preview(ext: ExtractedOpportunity, duplicates: list[Opportunity]) -> str:
    lines = [
        f"Type: {ext.type.value}",
        f"Company/Event: {ext.company or '(missing)'}",
        f"Role/Track: {ext.role or '(not specified)'}",
        f"Location: {ext.location or '(not specified)'}",
        f"Platform: {ext.platform or '(not specified)'}",
        f"Status: {ext.status.value}",
        f"Round: {ext.round or '-'}",
        f"Due: {ext.due_at or '(not specified)'}",
        f"Link: {ext.link or '-'}",
    ]
    if duplicates:
        lines.append(f"Warning: {len(duplicates)} possible duplicate(s) already tracked.")
    lines.append("Reply 'yes' to save or 'no' to cancel.")
    return "\n".join(lines)


def process_capture(
    repo: Repository,
    text: str = "",
    screenshot_path: Optional[str] = None,
    source: str = "telegram",
    llm_client: Optional[LLMClient] = None,
) -> CaptureOutcome:
    """Run Intake -> Shield -> Extractor -> Validator -> Pending Question."""
    shield = scan_untrusted_input(text)
    if shield.is_flagged:
        repo.log_audit(
            actor=source,
            action="capture",
            input_summary=mask_pii(text)[:200],
            decision="block",
            reason=f"Hidden instruction detected: {', '.join(shield.reasons)}",
            result="blocked",
        )
        return CaptureOutcome(
            status="blocked",
            message=f"Blocked: hidden instruction detected ({', '.join(shield.reasons)}).",
        )

    if screenshot_path:
        ext_res = extract_from_screenshot_file(
            screenshot_path, caption=shield.sanitized_text, client=llm_client
        )
    else:
        ext_res = extract_opportunity(shield.sanitized_text, client=llm_client)

    duplicates: list[Opportunity] = []
    if ext_res.opportunity is not None and ext_res.opportunity.company:
        duplicates = repo.find_duplicates(
            ext_res.opportunity.company,
            ext_res.opportunity.role,
            ext_res.opportunity.link,
        )

    decision = evaluate_policy(
        ext_res.opportunity,
        shield,
        duplicates,
        is_new_capture=True,
        repo=repo,
        actor=source,
        raw_summary=shield.sanitized_text,
    )

    if decision.action == "block":
        return CaptureOutcome(status="blocked", message=f"Blocked: {decision.reason}")

    if ext_res.opportunity is None:
        q = repo.add_pending_question(
            payload=json.dumps({"source": source, "raw": mask_pii(shield.sanitized_text)[:500]}),
            question=decision.questions[0] if decision.questions else "Please clarify the details.",
        )
        return CaptureOutcome(
            status="pending_confirmation",
            message=q.question,
            question_id=q.id,
        )

    preview = format_preview(ext_res.opportunity, duplicates)
    q = repo.add_pending_question(
        payload=json.dumps(
            {
                "kind": "new_capture",
                "source": source,
                "extracted": ext_res.opportunity.model_dump(mode="json"),
            }
        ),
        question=preview,
    )
    return CaptureOutcome(
        status="pending_confirmation",
        message=preview,
        question_id=q.id,
    )


def process_extension_capture(
    repo: Repository,
    text: str,
    llm_client: Optional[LLMClient] = None,
    on_saved: Optional[Callable[[Opportunity], None]] = None,
) -> CaptureOutcome:
    """Extension Track click: save immediately if company & role are clear; never duplicate."""
    shield = scan_untrusted_input(text)
    if shield.is_flagged:
        repo.log_audit(
            actor="extension",
            action="capture",
            input_summary=mask_pii(text)[:200],
            decision="block",
            reason=f"Hidden instruction detected: {', '.join(shield.reasons)}",
            result="blocked",
        )
        return CaptureOutcome(
            status="blocked",
            message=f"Blocked: hidden instruction detected ({', '.join(shield.reasons)}).",
        )

    ext_res = extract_opportunity(shield.sanitized_text, client=llm_client)
    ext = ext_res.opportunity
    if ext is None or not ext.is_relevant:
        if ext is not None and not ext.is_relevant:
            return CaptureOutcome(status="blocked", message="Ignored: page is not a job or hackathon.")
        q = repo.add_pending_question(
            payload=json.dumps({"source": "extension", "raw": mask_pii(shield.sanitized_text)[:500]}),
            question="Could not extract details clearly. Please enter Company and Role.",
        )
        return CaptureOutcome(status="pending_confirmation", message=q.question, question_id=q.id)

    dups = repo.find_duplicates(ext.company, ext.role, ext.link) if ext.company else []
    if dups:
        existing = dups[0]
        # Tracking another page of the same event updates the same card without duplicating
        merge_fields = {}
        for attr in (
            "location",
            "work_mode",
            "platform",
            "round",
            "next_step",
            "due_at",
            "registration_deadline",
            "start_date",
            "end_date",
            "skills",
            "eligibility",
            "hr_contact",
            "description",
        ):
            new_val = getattr(ext, attr, "")
            if new_val and new_val != getattr(existing, attr, ""):
                merge_fields[attr] = new_val
        if ext.rounds:
            repo.replace_rounds(existing.id, ext.rounds)

        if merge_fields or ext.rounds:
            updated = repo.update_opportunity(existing.id, **merge_fields) or existing
            repo.add_update(
                existing.id,
                source="extension",
                source_message_id=f"ext-merge-{existing.id}-{updated.updated_at}",
                summary=f"Updated from event page ({', '.join(merge_fields.keys()) or 'rounds'})",
            )
            repo.log_audit(
                actor="extension",
                action="capture",
                input_summary=f"{updated.company} - {updated.role}",
                decision="auto",
                reason="Merged update from another page of same event",
                result=f"updated #{existing.id}",
            )
            if on_saved:
                on_saved(updated)
            return CaptureOutcome(
                status="updated",
                message=f"Updated: {updated.company} - {updated.role or updated.type.value}",
                opportunity=updated,
            )

        repo.log_audit(
            actor="extension",
            action="capture",
            input_summary=f"{existing.company} - {existing.role}",
            decision="auto",
            reason="Duplicate prevented",
            result=f"already_tracked #{existing.id}",
        )
        return CaptureOutcome(
            status="already_tracked",
            message=f"Already tracked: {existing.company} - {existing.role or existing.type.value}",
            opportunity=existing,
        )

    unclear = (not ext.company.strip()) or (not ext.role.strip()) or (ext.confidence < 0.70)
    if unclear:
        preview = format_preview(ext, dups)
        q = repo.add_pending_question(
            payload=json.dumps(
                {
                    "kind": "new_capture",
                    "source": "extension",
                    "extracted": ext.model_dump(mode="json"),
                }
            ),
            question="Company or role is unclear. Please confirm:\n" + preview,
        )
        return CaptureOutcome(
            status="pending_confirmation",
            message=q.question,
            question_id=q.id,
        )

    initial_status = (
        OpportunityStatus.REGISTERED
        if ext.type == OpportunityType.HACKATHON
        else OpportunityStatus.APPLIED
    )
    opp = repo.create_opportunity(
        OpportunityCreate(
            type=ext.type,
            company=ext.company,
            role=ext.role,
            location=ext.location,
            work_mode=ext.work_mode,
            platform=ext.platform,
            link=ext.link,
            status=initial_status,
            round=ext.round,
            next_step=ext.next_step,
            due_at=ext.due_at,
            registration_deadline=ext.registration_deadline,
            start_date=ext.start_date,
            end_date=ext.end_date,
            skills=ext.skills,
            eligibility=ext.eligibility,
            hr_contact=ext.hr_contact,
            description=ext.description,
        )
    )
    if ext.rounds:
        repo.replace_rounds(opp.id, ext.rounds)
    repo.add_update(
        opp.id,
        source="extension",
        source_message_id=f"ext-{opp.id}",
        summary=ext.summary or f"Tracked via extension ({opp.status.value})",
    )
    repo.log_audit(
        actor="extension",
        action="capture",
        input_summary=f"{opp.company} - {opp.role}",
        decision="auto",
        reason="Extension Track click confirmed immediate save",
        result=f"saved #{opp.id}",
    )
    if on_saved:
        on_saved(opp)
    return CaptureOutcome(
        status="saved",
        message=f"Saved: {opp.company} - {opp.role}",
        opportunity=opp,
    )


def confirm_pending_question(
    repo: Repository,
    question_id: int,
    answer: str,
    on_saved: Optional[Callable[[Opportunity], None]] = None,
) -> CaptureOutcome:
    """Resolve a pending question; if 'yes', save the opportunity and run sync hooks."""
    open_questions = {q.id: q for q in repo.get_open_pending_questions()}
    q = open_questions.get(question_id)
    if not q:
        return CaptureOutcome(status="blocked", message="No matching open confirmation found.")

    repo.answer_pending_question(question_id, answer.strip())
    normalized = answer.strip().lower()
    if normalized not in {"yes", "y", "confirm", "save", "ok"}:
        repo.log_audit(
            actor="user",
            action="confirm_capture",
            input_summary=f"question_id={question_id}",
            decision="cancel",
            reason=f"User replied '{answer.strip()}'",
            result="cancelled",
        )
        return CaptureOutcome(status="blocked", message="Cancelled. Not saved.")

    payload = json.loads(q.payload)
    if payload.get("kind") == "new_capture":
        ext = ExtractedOpportunity.model_validate(payload["extracted"])
        opp = repo.create_opportunity(
            OpportunityCreate(
                type=ext.type,
                company=ext.company or "Unknown",
                role=ext.role,
                location=ext.location,
                work_mode=ext.work_mode,
                platform=ext.platform,
                link=ext.link,
                status=ext.status,
                round=ext.round,
                next_step=ext.next_step,
                due_at=ext.due_at,
                registration_deadline=ext.registration_deadline,
                start_date=ext.start_date,
                end_date=ext.end_date,
                skills=ext.skills,
                eligibility=ext.eligibility,
                hr_contact=ext.hr_contact,
                description=ext.description,
            )
        )
        if ext.rounds:
            repo.replace_rounds(opp.id, ext.rounds)
        repo.add_update(
            opp.id,
            source=payload.get("source", "telegram"),
            source_message_id=f"capture-{opp.id}-{question_id}",
            summary=ext.summary or f"Captured {opp.company} ({opp.status.value})",
        )
        repo.log_audit(
            actor="user",
            action="confirm_capture",
            input_summary=f"{opp.company} - {opp.role}",
            decision="save",
            reason="User confirmed capture",
            result=f"saved opportunity_id={opp.id}",
        )
        if on_saved:
            on_saved(opp)
        return CaptureOutcome(
            status="saved",
            message=f"Saved #{opp.id}: {opp.company} — {opp.role or opp.type.value} ({opp.status.value})",
            opportunity=opp,
        )

    if payload.get("kind") == "update_opportunity":
        opp_id = int(payload["opportunity_id"])
        updates = payload.get("updates", {})
        opp = repo.update_opportunity(opp_id, **updates)
        if opp and payload.get("source_message_id"):
            repo.add_update(
                opp.id,
                source=payload.get("source", "gmail"),
                source_message_id=payload["source_message_id"],
                summary=payload.get("summary", "User-confirmed update"),
            )
        if opp and on_saved:
            on_saved(opp)
        return CaptureOutcome(
            status="saved",
            message=f"Updated #{opp_id}: {opp.company} -> {opp.status.value}" if opp else "Opportunity not found.",
            opportunity=opp,
        )

    if payload.get("kind") == "mark_completed":
        opp_id = int(payload["opportunity_id"])
        opp = repo.update_opportunity(opp_id, status=OpportunityStatus.COMPLETED)
        if opp:
            repo.add_update(
                opp.id,
                source="user",
                source_message_id=f"completed-{opp.id}-{question_id}",
                summary="User confirmed interview/round completed",
            )
            repo.log_audit(
                actor="user",
                action="mark_completed",
                input_summary=f"#{opp.id} {opp.company}",
                decision="save",
                reason="User confirmed round/interview is completed",
                result="Completed",
            )
            if on_saved:
                on_saved(opp)
        return CaptureOutcome(
            status="saved",
            message=f"Marked #{opp_id} ({opp.company}) as Completed." if opp else "Opportunity not found.",
            opportunity=opp,
        )

    return CaptureOutcome(status="saved", message="Answer recorded.")


def format_call_ready_lookup(repo: Repository, company_query: str) -> str:
    """Return role, status, next step, and link for a company name."""
    matches = repo.search_by_company(company_query)
    if not matches:
        return f"No tracked opportunities found for '{company_query}'."
    lines = []
    for opp in matches[:5]:
        lines.append(
            f"#{opp.id} {opp.company} | {opp.role or opp.type.value}\n"
            f"Status: {opp.status.value} ({opp.round or 'no round'})\n"
            f"Next: {opp.next_step or '-'} | Due: {opp.due_at or '-'}\n"
            f"Link: {opp.link or '-'}"
        )
    return "\n\n".join(lines)
