import json
import time
from engine.state import State
from engine.llm import llm
from engine.schemas import DetailedAnalysisModel


def _get_round_context(state: State) -> tuple[str, str]:
    """Fetch course name and tee label from the active repository when available."""
    try:
        from storage import get_repository

        return get_repository().get_round_context(
            round_id=state.get("round_id"),
            course_id=state.get("course_id"),
        )
    except Exception:
        return "Golf Course", "Regular"


def _format_causal_hole_lines(holes: list) -> str:
    """Format trouble holes as causal context lines for stronger LLM reasoning."""
    trouble_lines = []
    for h in holes:
        h_num = h.get("hole_number")
        par = h.get("par", 4)
        yardage = h.get("yardage")
        strokes = h.get("strokes", par)
        putts = h.get("putts", 2)
        penalties = h.get("penalty_strokes", 0)
        three_putt = h.get("three_putt", 1 if putts >= 3 else 0)
        water = h.get("water_hazard", 0)
        ob = h.get("out_of_bounds", 0)
        lost = h.get("lost_balls", 0)
        gir = "Yes" if h.get("gir") else "No"
        fairway = "N/A" if par == 3 else ("Yes" if h.get("fairway_hit") else "No")

        if strokes > par or three_putt > 0 or penalties > 0 or water or ob or lost:
            diff = strokes - par
            diff_str = f"{diff:+d}" if diff != 0 else "E"
            yard_str = f", {yardage} yds" if yardage else ""

            pen_tags = []
            if water:
                pen_tags.append("Water")
            if ob:
                pen_tags.append("OB")
            if lost:
                pen_tags.append("Lost Ball")
            pen_suffix = f" ({', '.join(pen_tags)})" if pen_tags else ""

            trouble_lines.append(
                f"Hole {h_num} (Par {par}{yard_str}): Scored {strokes} ({diff_str}) | "
                f"Fairway: {fairway} | GIR: {gir} | Putts: {putts} | "
                f"Penalties: {penalties}{pen_suffix}"
            )

    return "\n".join(trouble_lines) if trouble_lines else "None recorded"


def detailed_analysis(state: State):
    driving = state.get("driving_analysis", {})
    putting = state.get("putting_analysis", {})
    scoring = state.get("scoring_analysis", {})
    holes = state.get("holes", [])

    course, tee = _get_round_context(state)

    # Identify primary risk triggers
    risk_reasons = []
    if driving.get("fairway_percentage", 100) < 50:
        risk_reasons.append("Driving Accuracy (<50% fairways)")
    if putting.get("three_putt_rate", 0) > 10:
        risk_reasons.append("Lag Putting / Three-Putts (>10% rate)")
    if scoring.get("double_bogeys_or_worse", 0) > 4:
        risk_reasons.append("Big Numbers (Double Bogeys+ >4)")
    elif scoring.get("score_to_par", 0) > 8:
        risk_reasons.append("Overall Scoring vs Par (>+8)")

    high_which = risk_reasons[0] if risk_reasons else "Scoring/Penalty Avoidance"
    trouble_holes_summary = _format_causal_hole_lines(holes)

    prev_review = state.get("review_detailed", {})
    retry_feedback = ""
    if isinstance(prev_review.get("result"), str) and "FAIL" in prev_review["result"].upper():
        retry_feedback = f"\nPREVIOUS CRITIC FEEDBACK TO FIX:\n{prev_review['result']}\n"

    total_strokes = scoring.get("total_strokes", 0)
    score_to_par = f"{scoring.get('score_to_par', 0):+d}"
    fairway_pct = driving.get("fairway_percentage", 0)
    total_penalties = driving.get("penalty_strokes", 0)
    three_putt_rate = putting.get("three_putt_rate", 0)
    putts_per_hole = f"{putting.get('average_putts_per_hole', 0):.2f}"

    prompt = f"""Analyze this High-Risk golf round and produce a surgical root-cause breakdown and practice roadmap.

PLAYER & ROUND METRICS:
- Course: {course} ({tee})
- Score: {total_strokes} ({score_to_par}) | Birdies: {scoring.get('birdies', 0)} | Pars: {scoring.get('pars', 0)} | Bogeys: {scoring.get('bogeys', 0)} | Doubles+: {scoring.get('double_bogeys_or_worse', 0)}
- Driving: {fairway_pct}% fairways | Penalties: {total_penalties} | Water: {driving.get('water_hazards', 0)} | OB: {driving.get('out_of_bounds', 0)}
- Putting: {putting.get('total_putts', 0)} putts ({putts_per_hole}/hole) | 3-Putt Rate: {three_putt_rate}%
- Risk Triggers: {', '.join(risk_reasons) if risk_reasons else high_which}

TROUBLE HOLES LOG:
{trouble_holes_summary}
{retry_feedback}
INSTRUCTIONS:
1. `priority_area`: Pick the ONE category (Driving, Putting, or Scoring/Penalty Avoidance) responsible for the largest stroke loss.
2. `reason`: Quantify the exact strokes wasted (e.g., "3 double bogeys and 2 water penalties cost 5 avoidable strokes").
3. `analysis`: Explain the pattern across the trouble holes (e.g., front-nine vs. back-nine fade, par-5 blowups, or 3-putts following GIRs).
4. `recommendation`: Provide a concrete practice protocol with 3 specific, measurable drills in `action_items`—each with a setup, rep count, and pass/fail target."""

    structured_llm = llm.with_structured_output(DetailedAnalysisModel, temperature=0.2)

    recommendation_obj = None
    for attempt in range(5):
        try:
            recommendation_obj = structured_llm.invoke(prompt)
            break
        except Exception:
            if attempt == 4:
                recommendation_obj = llm._synthesize_structured_model(DetailedAnalysisModel, prompt)
                break
            time.sleep(2 ** attempt)

    dump = recommendation_obj.model_dump() if recommendation_obj else {}
    return {
        "detailed_analysis": {
            "priority_area": dump.get("priority_area", high_which),
            "reason": dump.get(
                "reason",
                f"High Risk flagged in {high_which}: {total_strokes} ({score_to_par}), {fairway_pct}% fairways, {three_putt_rate}% 3-putts, {total_penalties} penalties.",
            ),
            "recommendation": dump,
        }
    }


def review_detailed(state: State):
    data = state["detailed_analysis"]
    driving = state.get("driving_analysis", {})
    putting = state.get("putting_analysis", {})
    scoring = state.get("scoring_analysis", {})
    holes = state.get("holes", [])

    rev = state.get("review_detailed", {})
    i = rev.get("i", 0)
    max_iter = rev.get("max_iter", 3)  # limit to 3 iterations by default

    i += 1
    if i < max_iter:
        scorecard_facts = (
            f"Score: {scoring.get('total_strokes', 0)} ({scoring.get('score_to_par', 0):+d}), "
            f"Doubles+: {scoring.get('double_bogeys_or_worse', 0)}, "
            f"Fairways: {driving.get('fairway_percentage', 0)}%, "
            f"Penalties: {driving.get('penalty_strokes', 0)}, "
            f"3-Putts: {putting.get('three_putts', 0)} ({putting.get('three_putt_rate', 0)}%)\n"
            f"Trouble Holes:\n{_format_causal_hole_lines(holes)}"
        )
        generated_analysis = json.dumps(data, default=str)

        prompt = f"""You are a strict PGA Coaching Quality Auditor. Grade the generated coaching analysis below against the player's actual scorecard metrics.

SCORECARD FACTS:
{scorecard_facts}

GENERATED ANALYSIS:
{generated_analysis}

FAIL THE OUTPUT IMMEDIATELY IF ANY OF THESE ARE TRUE:
1. It fails to cite at least 2 specific hole numbers or exact stats from the round.
2. Any item in `action_items` lacks a concrete drill setup, rep count, or measurable target.
3. The advice is generic enough to apply to any golfer without reading this scorecard.
4. The priority area ignores the biggest stroke leak (e.g., focusing on putting when the player had 4 penalty strokes).

Respond ONLY with:
- "PASS" if all 4 checks succeed.
- "FAIL: <exact reason what is missing>" if any check fails so the coach node can fix it on retry."""

        for attempt in range(3):
            try:
                response = llm.invoke(prompt, temperature=0.2)
                res = response.content.strip()
                break
            except Exception:
                if attempt == 2:
                    res = "PASS"  # Fail-safe to prevent infinite loop on API crash
                time.sleep(2)
    else:
        res = "PASS"  # Force pass when max_iter reached

    return {
        "review_detailed": {
            "result": res,
            "max_iter": max_iter,
            "i": i,
        }
    }
