from engine.state import State
from storage import get_repository


def load_round(state: State):
    # 1. Use dynamically provided holes if they exist in state
    if state.get("holes") and len(state["holes"]) > 0:
        return {"holes": state["holes"]}

    repo = get_repository()

    # 2. If round_id is provided, load normalized hole scores + real par/yardage
    round_id = state.get("round_id")
    if round_id:
        try:
            loaded_holes = repo.get_round_holes_for_engine(int(round_id))
            if loaded_holes:
                return {"holes": loaded_holes}
        except Exception:
            pass

    # 3. Fallback to benchmark round scorecard
    return {
        "holes": repo.get_benchmark_round_holes(1)
    }