from typing import TypedDict, Literal, List, Optional
from pydantic import BaseModel, Field

# ---------------------------------------------------------
# Existing State Types (TypedDict)
# ---------------------------------------------------------
class Hole(TypedDict):
    hole_number: int
    par: int
    strokes: int
    putts: int
    gir: int
    fairway_hit: int
    lost_balls: int
    three_putt: int
    penalty_strokes: int
    water_hazard: int
    out_of_bounds: int

class ValidateResult(TypedDict):
    valid: bool
    error: list[str]

class DrivingAnalysis(TypedDict):
    fairway_hit: int
    total_fairway: int
    fairway_percentage: float
    lost_balls: int
    water_hazards: int
    out_of_bounds: int
    penalty_strokes: int

class PuttingAnalysis(TypedDict):
    total_putts: int
    average_putts_per_hole: float
    three_putts: int
    three_putt_rate: float

class ScoringAnalysis(TypedDict):
    total_strokes: int
    total_par: int
    score_to_par: int
    birdies: int
    pars: int
    bogeys: int
    double_bogeys_or_worse: int

class RiskAnalysis(TypedDict):
    driving_risk: str
    putting_risk: str
    scoring_risk: list  # list of two strings: score_to_par risk + double bogey risk
    overall_risk: str   # "High" or "Normal"

class ReviewDetailed(TypedDict):
    result: str
    max_iter: int
    i: int

# ---------------------------------------------------------
# Structured LLM Output Schemas (Pydantic)
# ---------------------------------------------------------
class Recommendation(BaseModel):
    title: str = Field(description="A short title for this recommendation.")
    problem: str = Field(description="One sentence describing the core problem.")
    recommendation: str = Field(description="A detailed action plan.")
    action_items: List[str] = Field(description="A 3-step actionable roadmap.")

class DetailedAnalysisModel(BaseModel):
    priority_area: str = Field(description="The area of the game requiring the most focus (e.g. Putting, Driving).")
    severity: str = Field(description="High, Medium, or Low severity.")
    reason: str = Field(description="Reasoning behind this priority selection.")
    analysis: str = Field(description="Detailed analysis of the metrics driving this risk.")
    recommendation: Recommendation

class DetailedAnalysis(TypedDict):
    priority_area: str
    reason: str
    recommendation: DetailedAnalysisModel # Replaced plain string with structured model

class OverallAnalysisModel(BaseModel):
    summary: str = Field(description="A 2-3 sentence overall assessment of the round.")
    strengths: List[str] = Field(description="List of areas where the player performed well.")
    weaknesses: List[str] = Field(description="List of areas needing improvement.")
    priority: str = Field(description="The single most important area to practice before the next round.")
    next_step: str = Field(description="One specific practice drill or strategy for the next round.")

class OverallAnalysis(TypedDict):
    query: str
    answer: OverallAnalysisModel # Replaced plain string with structured model
