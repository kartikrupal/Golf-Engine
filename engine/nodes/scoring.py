from engine.state import State


def scoring_analysis(state: State):
    total_strokes = 0
    total_par = 0
    birdies = 0
    pars = 0
    bogeys = 0
    double_bogeys_or_worse = 0

    for elem in state["holes"]:
        total_strokes += elem["strokes"]
        total_par += elem["par"]
        diff = elem["strokes"] - elem["par"]
        if diff <= -1:
            birdies += 1
        elif diff == 0:
            pars += 1
        elif diff == 1:
            bogeys += 1
        else:
            double_bogeys_or_worse += 1

    score_to_par = total_strokes - total_par

    return {
        "scoring_analysis": {
            "total_strokes": total_strokes,
            "total_par": total_par,
            "score_to_par": score_to_par,
            "birdies": birdies,
            "pars": pars,
            "bogeys": bogeys,
            "double_bogeys_or_worse": double_bogeys_or_worse,
        },
        "insights": [f"Your Overall Score is {total_strokes} ({'+' if score_to_par >= 0 else ''}{score_to_par} to par)"],
    }