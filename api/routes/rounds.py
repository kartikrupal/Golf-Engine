from fastapi import APIRouter, HTTPException, File, UploadFile, Depends
from pydantic import BaseModel
from typing import List, Dict, Any, Optional
import asyncio
import json
import threading
from uuid import UUID

from engine.workflow import workflow
from engine.llm import llm, PGA_COACH_SYSTEM_PROMPT
from storage import get_repository
from api.auth import get_current_user

router = APIRouter()

# Per-round in-flight lock guard so concurrent requests cannot collide on the same thread_id
_ANALYSIS_LOCKS_GUARD = threading.Lock()
_ANALYSIS_LOCKS: Dict[str, threading.Lock] = {}


def _get_thread_lock(thread_id: str) -> threading.Lock:
    with _ANALYSIS_LOCKS_GUARD:
        lock = _ANALYSIS_LOCKS.get(thread_id)
        if lock is None:
            lock = threading.Lock()
            _ANALYSIS_LOCKS[thread_id] = lock
        return lock


def build_thread_id(user_id: UUID, round_id: int) -> str:
    """Namespace LangGraph thread_id strictly by authenticated user and round."""
    return f"user_{user_id}:round_{round_id}"

# ---------------------------------------------------------
# Schemas
# ---------------------------------------------------------
class RoundCreate(BaseModel):
    course_id: Optional[int] = None
    tee_key: Optional[str] = None
    tee_label: Optional[str] = None
    played_at: str
    notes: Optional[str] = None

class HoleScoreUpsert(BaseModel):
    strokes: int
    putts: int
    gir: bool
    fairway_hit: bool
    penalty_strokes: int
    lost_balls: int
    water_hazard: bool
    out_of_bounds: bool
    chips: int

class AnalyzeRequest(BaseModel):
    round_id: int

class ChatMessage(BaseModel):
    role: str
    content: str

class ChatRequest(BaseModel):
    message: str
    history: Optional[List[ChatMessage]] = None

class CompleteRoundCreate(BaseModel):
    course_id: Optional[int] = None
    tee_key: Optional[str] = None
    tee_label: Optional[str] = None
    played_at: str
    notes: Optional[str] = None
    scores: List[Dict[str, Any]]


def _require_owned_round(round_id: int, user_id: UUID) -> Dict[str, Any]:
    """Fetch a round only if it belongs to the authenticated player."""
    round_record = get_repository().get_round_details(round_id, user_id=str(user_id))
    if not round_record:
        raise HTTPException(status_code=404, detail="Round not found")
    return round_record


# ---------------------------------------------------------
# Routes (all scoped to the authenticated player)
# ---------------------------------------------------------

@router.post("")
def create_draft_round(payload: RoundCreate, user_id: UUID = Depends(get_current_user)):
    """Creates a new round owned by the authenticated player."""
    try:
        return get_repository().create_round(
            user_id=str(user_id),
            course_id=payload.course_id,
            tee_key=payload.tee_key,
            tee_label=payload.tee_label,
            played_at=payload.played_at,
            notes=payload.notes,
            status="in_progress",
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Failed to create round: {exc}")


@router.put("/{round_id}/holes/{hole_number}")
def upsert_hole(
    round_id: int,
    hole_number: int,
    payload: HoleScoreUpsert,
    user_id: UUID = Depends(get_current_user),
):
    """Upserts a single hole score for a round owned by the current player."""
    _require_owned_round(round_id, user_id)
    try:
        get_repository().upsert_hole_score(round_id, hole_number, payload.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    return {"status": "saved", "hole": hole_number}


@router.post("/{round_id}/complete")
def complete_round(round_id: int, user_id: UUID = Depends(get_current_user)):
    """Marks the player's round as completed."""
    _require_owned_round(round_id, user_id)
    get_repository().complete_round(round_id)
    return {"status": "completed"}


@router.post("/{round_id}/analyze")
async def analyze_round(round_id: int, user_id: UUID = Depends(get_current_user)):
    """Runs the LangGraph engine with user-scoped thread_id and concurrency guard."""
    repo = get_repository()
    round_record = _require_owned_round(round_id, user_id)

    formatted_holes = repo.get_round_holes_for_engine(round_id)
    if not formatted_holes:
        raise HTTPException(status_code=400, detail="Round has no holes recorded")

    thread_id = build_thread_id(user_id, round_id)
    lock = _get_thread_lock(thread_id)
    if not lock.acquire(blocking=False):
        raise HTTPException(
            status_code=409,
            detail="Analysis is already running for this round. Please wait a moment.",
        )

    repo.update_round_analysis_status(round_id, "queued")

    try:
        result = await asyncio.to_thread(
            workflow.invoke,
            {
                "round_id": round_id,
                "course_id": round_record.get("course_id", 1),
                "holes": formatted_holes,
                "insights": [],
            },
            {"configurable": {"thread_id": thread_id}},
        )

        if not result.get("validate_round", {}).get("valid", False):
            repo.update_round_analysis_status(round_id, "failed")
            raise HTTPException(status_code=400, detail=result.get("validate_round", {}).get("error"))

        repo.save_round_analysis(round_id, result)
        return result
    except HTTPException:
        raise
    except Exception as e:
        print(f"Analysis Error: {str(e)}")
        repo.update_round_analysis_status(round_id, "failed")
        raise HTTPException(status_code=500, detail="An error occurred during round analysis.")
    finally:
        lock.release()


@router.get("")
def list_rounds(user_id: UUID = Depends(get_current_user)):
    """Lists ONLY rounds belonging to the authenticated player."""
    return get_repository().list_rounds(user_id=str(user_id))


@router.get("/{round_id}")
def get_round(round_id: int, user_id: UUID = Depends(get_current_user)):
    """Get a single round owned by the authenticated player."""
    return _require_owned_round(round_id, user_id)


@router.delete("/{round_id}")
def delete_round(round_id: int, user_id: UUID = Depends(get_current_user)):
    """Deletes a round owned by the authenticated player."""
    _require_owned_round(round_id, user_id)
    get_repository().delete_round(round_id)
    return {"status": "deleted", "round_id": round_id}


@router.post("/save-complete")
def save_complete_round(payload: CompleteRoundCreate, user_id: UUID = Depends(get_current_user)):
    """Creates a complete round owned by the player in one transaction."""
    try:
        round_id = get_repository().save_complete_round(
            user_id=str(user_id),
            course_id=payload.course_id,
            tee_key=payload.tee_key,
            tee_label=payload.tee_label,
            played_at=payload.played_at,
            notes=payload.notes,
            scores=payload.scores,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {"status": "saved", "round_id": round_id}


@router.post("/{round_id}/chat")
async def chat_with_coach(round_id: int, payload: ChatRequest, user_id: UUID = Depends(get_current_user)):
    """Interactive debrief chat with PGA Coach scoped to the player's round."""
    round_data = _require_owned_round(round_id, user_id)
    course_name = (round_data.get("courses") or {}).get("name", "Golf Course")

    scores = round_data.get("scores") or []
    analyses = round_data.get("round_analyses") or []
    analysis = analyses[0] if analyses else {}

    tot_strokes = sum(s.get("strokes", 0) for s in scores)
    tot_putts = sum(s.get("putts", 0) for s in scores)
    fairways_hit = sum(1 for s in scores if s.get("fairway_hit"))
    penalties = sum(s.get("penalty_strokes", 0) for s in scores)

    from langchain_core.messages import SystemMessage, HumanMessage, AIMessage
    from engine.nodes.detailed_analysis import _format_causal_hole_lines

    all_hole_lines = []
    for s in scores:
        h_num = s.get("hole_number")
        par = s.get("par", 4)
        yard = f", {s['yardage']} yds" if s.get("yardage") else ""
        diff = s.get("strokes", par) - par
        fw = "N/A" if par == 3 else ("Yes" if s.get("fairway_hit") else "No")
        gir = "Yes" if s.get("gir") else "No"
        pen_flags = []
        if s.get("water_hazard"):
            pen_flags.append("Water")
        if s.get("out_of_bounds"):
            pen_flags.append("OB")
        if s.get("lost_balls"):
            pen_flags.append("Lost")
        pen_note = f" ({', '.join(pen_flags)})" if pen_flags else ""
        all_hole_lines.append(
            f"Hole {h_num} (Par {par}{yard}): Scored {s.get('strokes')} ({diff:+d}) | "
            f"Fairway: {fw} | GIR: {gir} | Putts: {s.get('putts')} | Penalties: {s.get('penalty_strokes', 0)}{pen_note}"
        )

    trouble_summary = _format_causal_hole_lines(scores)

    prompt_context = f"""{PGA_COACH_SYSTEM_PROMPT}

ROUND OVERVIEW:
- Course: {course_name} ({round_data.get('tee_label', 'Regular')})
- Total Strokes: {tot_strokes}, Total Putts: {tot_putts}
- Fairways Hit: {fairways_hit}, Penalties: {penalties}
- Risk Analysis: {json.dumps(analysis.get('risk_analysis', {}))}

TROUBLE HOLES LOG:
{trouble_summary}

FULL HOLE-BY-HOLE SCORECARD:
{chr(10).join(all_hole_lines)}
"""

    messages = [SystemMessage(content=prompt_context)]
    if payload.history:
        for m in payload.history[-6:]:
            if m.role == "user":
                messages.append(HumanMessage(content=m.content))
            elif m.role == "assistant":
                messages.append(AIMessage(content=m.content))
    messages.append(HumanMessage(content=payload.message))

    try:
        reply_msg = await asyncio.to_thread(llm.invoke, messages, 0.45)
        reply_text = reply_msg.content if hasattr(reply_msg, "content") else str(reply_msg)
    except Exception:
        reply_text = (
            f"Reviewing {course_name} ({tot_strokes} strokes, {tot_putts} putts, {penalties} penalties): "
            f"target your highest-loss holes ({trouble_summary.splitlines()[0] if trouble_summary != 'None recorded' else 'over-par holes'}) "
            "with a 30-yard tee-corridor drill (7/10 inside corridor) and 30-foot lag putting (8/10 inside 3 ft)."
        )

    return {"reply": reply_text}


@router.post("/extract-scorecard")
async def extract_scorecard(
    file: UploadFile = File(...),
    user_id: UUID = Depends(get_current_user),
):
    pass
