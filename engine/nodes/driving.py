from engine.state import State


def driving_analysis(state: State):
    holes = state["holes"]
    fairway_hit = 0
    fairway_opportunities = 0
    lost_balls = 0
    water_hazards = 0
    out_of_bounds = 0
    penalty_strokes = 0

    for elem in holes:
        lost_balls += elem["lost_balls"]
        water_hazards += elem["water_hazard"]
        out_of_bounds += elem["out_of_bounds"]
        penalty_strokes += elem["penalty_strokes"]
        if elem["par"] != 3:
            fairway_opportunities += 1
            if elem["fairway_hit"] == 1:
                fairway_hit += 1

    fairway_percentage = round((fairway_hit / fairway_opportunities) * 100, 2) if fairway_opportunities > 0 else 0.0

    return {
        "driving_analysis": {
            "fairway_hit": fairway_hit,
            "total_fairway": fairway_opportunities,
            "fairway_percentage": fairway_percentage,
            "lost_balls": lost_balls,
            "water_hazards": water_hazards,
            "out_of_bounds": out_of_bounds,
            "penalty_strokes": penalty_strokes,
        },
        "insights": [f"Fairway Hitting Percentage is {fairway_percentage} %"],
    }