import operator
from typing import TypedDict, Annotated

from engine.schemas import (
    Hole,
    DrivingAnalysis,
    PuttingAnalysis,
    ScoringAnalysis,
    RiskAnalysis,
    OverallAnalysis,
    DetailedAnalysis,
    ReviewDetailed,
    ValidateResult
)


class State(TypedDict):
    round_id: int
    course_id: int
    holes: list[Hole]
    driving_analysis: DrivingAnalysis
    putting_analysis: PuttingAnalysis
    scoring_analysis: ScoringAnalysis
    insights: Annotated[list[str], operator.add]
    risk_analysis: RiskAnalysis
    overall_analysis: OverallAnalysis
    detailed_analysis: DetailedAnalysis
    review_detailed:ReviewDetailed
    final_report: str
    validate_round: ValidateResult

