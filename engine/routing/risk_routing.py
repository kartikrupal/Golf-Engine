from typing import Literal

from engine.state import State

def route_to_risk(state: State) -> Literal["DetailedAnalysis", "OverallAnalysis"]:
    if state["risk_analysis"]["overall_risk"] == "High":
        return "DetailedAnalysis"
    else:
        return "OverallAnalysis"

def route_after_detailed(state: State) -> Literal['FAIL', 'PASS']:
    res = state.get('review_detailed', {}).get("result", "PASS")
    if isinstance(res, str) and "FAIL" in res.upper():
        return "FAIL"
    return "PASS"

def route_after_validate(state: State) -> list[str]:
    if state.get("validate_round", {}).get("valid", False):
        return ["DrivingAnalysis", "PuttingAnalysis", "ScoringAnalysis"]
    else:
        return ["__end__"]