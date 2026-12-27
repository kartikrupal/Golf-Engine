import time
from engine.state import State
from engine.llm import llm
from engine.schemas import OverallAnalysisModel
from engine.nodes.detailed_analysis import _format_causal_hole_lines, _get_round_context


def overall_analysis(state: State):
    driving = state.get("driving_analysis", {})
    putting = state.get("putting_analysis", {})
    scoring = state.get("scoring_analysis", {})
    insights = state.get("insights", [])
    holes = state.get("holes", [])

    course, tee = _get_round_context(state)
    notable_holes = _format_causal_hole_lines(holes)
    total_strokes = scoring.get("total_strokes", 0)
    total_par = scoring.get("total_par", 0)
    score_to_par = f"{scoring.get('score_to_par', 0):+d}"

    prompt = f"""Analyze this Normal-Risk golf round and produce a concise, scorecard-grounded Strokes Gained debrief.

PLAYER & ROUND METRICS:
- Course: {course} ({tee}) | Holes Played: {len(holes)}
- Score: {total_strokes} (Par {total_par}, {score_to_par}) | Birdies: {scoring.get('birdies', 0)} | Pars: {scoring.get('pars', 0)} | Bogeys: {scoring.get('bogeys', 0)} | Doubles+: {scoring.get('double_bogeys_or_worse', 0)}
- Driving: {driving.get('fairway_hit', 0)}/{driving.get('total_fairway', 0)} fairways ({driving.get('fairway_percentage', 0)}% fairways) | Penalties: {driving.get('penalty_strokes', 0)} | Lost Balls: {driving.get('lost_balls', 0)}
- Putting: {putting.get('total_putts', 0)} total putts ({putting.get('average_putts_per_hole', 0):.2f}/hole) | 3-Putt Rate: {putting.get('three_putt_rate', 0)}%
- Key Insights: {insights if insights else 'Standard round'}

NOTABLE OVER-PAR / PENALTY HOLES:
{notable_holes}

INSTRUCTIONS:
1. `summary`: 2-3 sentence assessment citing exact score ({total_strokes}, {score_to_par}) and key metrics.
2. `strengths`: 2-3 specific strengths backed by exact round numbers or hole numbers.
3. `weaknesses`: 2-3 specific stroke leaks backed by exact hole numbers or metrics (no generic cliches).
4. `priority`: The single highest-ROI practice focus before the next round.
5. `next_step`: One concrete drill including Drill Name, Setup & Constraints, and Measurable Success Criteria."""

    structured_llm = llm.with_structured_output(OverallAnalysisModel, temperature=0.25)

    answer_obj = None
    for attempt in range(5):
        try:
            answer_obj = structured_llm.invoke(prompt)
            break
        except Exception:
            if attempt == 4:
                answer_obj = llm._synthesize_structured_model(OverallAnalysisModel, prompt)
                break
            time.sleep(2 ** attempt)

    return {
        "overall_analysis": {
            "query": prompt,
            "answer": answer_obj.model_dump() if answer_obj else {},
        }
    }
