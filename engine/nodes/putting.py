from engine.state import State


def putting_analysis(state: State):
    total_putts = 0
    three_putts = 0

    for elem in state["holes"]:
        total_putts += elem["putts"]
        if elem["putts"] >= 3:
            three_putts += 1

    num_holes = len(state["holes"])
    average_putts_per_hole = round(total_putts / num_holes, 2) if num_holes > 0 else 0.0
    three_putt_rate = round((three_putts / num_holes) * 100, 2) if num_holes > 0 else 0.0

    return {
        "putting_analysis": {
            "total_putts": total_putts,
            "average_putts_per_hole": average_putts_per_hole,
            "three_putts": three_putts,
            "three_putt_rate": three_putt_rate,
        },
        "insights": [
            f"Average Putts per hole is {average_putts_per_hole} and Three Putts Rate is {three_putt_rate} % per hole"
        ],
    }
