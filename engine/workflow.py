import os
import sqlite3
from pathlib import Path
from langgraph.graph import StateGraph, START, END

from engine.state import State
from engine.nodes.load_round import load_round
from engine.nodes.validate import validate_round
from engine.nodes.driving import driving_analysis
from engine.nodes.putting import putting_analysis
from engine.nodes.scoring import scoring_analysis
from engine.nodes.risk import risk_analysis
from engine.nodes.detailed_analysis import detailed_analysis, review_detailed
from engine.nodes.overall_analysis import overall_analysis
from engine.routing.risk_routing import route_to_risk, route_after_detailed, route_after_validate

# Graph Build
graph = StateGraph(State)

# Nodes
graph.add_node("Load Round", load_round)
graph.add_node("Validate Round", validate_round)
graph.add_node("PuttingAnalysis", putting_analysis)
graph.add_node("DrivingAnalysis", driving_analysis)
graph.add_node("ScoringAnalysis", scoring_analysis)
graph.add_node("RiskAnalysis", risk_analysis)
graph.add_node("DetailedAnalysis", detailed_analysis)
graph.add_node("ReviewDetailed", review_detailed)
graph.add_node("OverallAnalysis", overall_analysis)

# Edges
graph.add_edge(START, "Load Round")
graph.add_edge("Load Round", "Validate Round")

# Fan-out: validate -> three parallel analyses
graph.add_conditional_edges("Validate Round", route_after_validate)

# Fan-in: all three analyses must complete before risk
graph.add_edge("DrivingAnalysis", "RiskAnalysis")
graph.add_edge("PuttingAnalysis", "RiskAnalysis")
graph.add_edge("ScoringAnalysis", "RiskAnalysis")

# Conditional routing based on risk level
graph.add_conditional_edges("RiskAnalysis", route_to_risk)

# Reflection loop
graph.add_edge("DetailedAnalysis", "ReviewDetailed")
graph.add_conditional_edges("ReviewDetailed", route_after_detailed, {"FAIL": "DetailedAnalysis", "PASS": END})

graph.add_edge("OverallAnalysis", END)


def _build_checkpointer():
    """Create durable SQLite checkpointer; fail fast in production if unavailable."""
    is_prod = os.getenv("ENVIRONMENT", "development").strip().lower() == "production"
    checkpoint_path = Path(
        os.getenv("CHECKPOINT_DB_PATH")
        or (Path(__file__).resolve().parent.parent / "storage" / "checkpoints.sqlite")
    )
    try:
        from langgraph.checkpoint.sqlite import SqliteSaver

        checkpoint_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(checkpoint_path), check_same_thread=False, timeout=10.0)
        conn.execute("PRAGMA journal_mode = WAL")
        conn.execute("PRAGMA busy_timeout = 5000")
        return SqliteSaver(conn), "sqlite"
    except (ImportError, ModuleNotFoundError) as exc:
        if is_prod:
            raise RuntimeError(
                "Durable checkpointer required in production: install langgraph-checkpoint-sqlite "
                "(or configure Postgres checkpointer)."
            ) from exc
        from langgraph.checkpoint.memory import MemorySaver
        return MemorySaver(), "memory"


memory, checkpointer_backend = _build_checkpointer()

# Compile with durable checkpointer
workflow = graph.compile(checkpointer=memory)
