from engine.state import State


def risk_analysis(state: State):
    driving = state["driving_analysis"]
    putting = state["putting_analysis"]
    scoring = state["scoring_analysis"]
    temp_overall_risk = 0

    # DRIVING RISK
    if driving["fairway_percentage"] < 50:
        driving_risk = (
            f"Fairway Percentage is Low {driving['fairway_percentage']} %, It is at Higher Risk"
        )
        temp_overall_risk = 1
    elif 50 <= driving["fairway_percentage"] <= 75:
        driving_risk = (
            f"Fairway Percentage is Good {driving['fairway_percentage']}% but needs Improvement — Medium Driving Risk"
        )
    else:
        driving_risk = (
            f"Fairway Percentage {driving['fairway_percentage']} % is Great, keep it up — Very Low Risk"
        )

    # PUTTING RISK
    if putting["three_putt_rate"] < 5:
        putting_risk = (
            f"Number of Three Putts: {putting['three_putts']} — Low Risk"
        )
    elif 5 <= putting["three_putt_rate"] < 10:
        putting_risk = (
            f"Number of Three Putts: {putting['three_putts']} — Medium Risk"
        )
    else:
        putting_risk = (
            f"Number of Three Putts: {putting['three_putts']} — High Risk"
        )
        temp_overall_risk = 1

    # SCORING RISK
    if scoring["double_bogeys_or_worse"] < 2:
        temp1 = f"Double Bogeys or Worse: {scoring['double_bogeys_or_worse']} — Low Risk."
    elif 2 <= scoring["double_bogeys_or_worse"] < 4:
        temp1 = f"Double Bogeys or Worse: {scoring['double_bogeys_or_worse']} — Medium Risk."
    else:
        temp1 = f"Double Bogeys or Worse: {scoring['double_bogeys_or_worse']} — High Risk."
        temp_overall_risk = 1

    if scoring["score_to_par"] < 4:
        temp2 = f"Score to Par: {scoring['score_to_par']} — Low Risk."
    elif 4 <= scoring["score_to_par"] <= 8:
        temp2 = f"Score to Par: {scoring['score_to_par']} — Medium Risk."
    else:
        temp2 = f"Score to Par: {scoring['score_to_par']} — High Risk."
        temp_overall_risk = 1

    scoring_risk = [temp1, temp2]
    overall_risk = "High" if temp_overall_risk == 1 else "Normal"

    return {
        "risk_analysis": {
            "driving_risk": driving_risk,
            "putting_risk": putting_risk,
            "scoring_risk": scoring_risk,
            "overall_risk": overall_risk,
        }
    }