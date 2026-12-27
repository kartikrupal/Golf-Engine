import sys
import io

# Fix Windows console encoding so LLM emoji/unicode prints cleanly
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

from engine.workflow import workflow


def run_engine(round_id: int = 1, course_id: int = 1):
    print("=" * 60)
    print("         ⛳  GOLF ENGINE — ROUND ANALYSIS  ⛳")
    print("=" * 60)

    print("\n▶ Running workflow...\n")

    result = workflow.invoke(
        {
            "round_id": round_id,
            "course_id": course_id,
            "holes": [],      # load_round node fills this from storage/golf.db
            "insights": [],   # accumulates via Annotated[list, operator.add]
        },
        config={"configurable": {"thread_id": f"round-{round_id}"}}
    )

    # ── Driving ──────────────────────────────────────────────
    print("─" * 60)
    print("🏌️  DRIVING ANALYSIS")
    print("─" * 60)
    d = result["driving_analysis"]
    print(f"  Fairways Hit        : {d['fairway_hit']} / {d['total_fairway']}  ({d['fairway_percentage']}%)")
    print(f"  Lost Balls          : {d['lost_balls']}")
    print(f"  Water Hazards       : {d['water_hazards']}")
    print(f"  Out of Bounds       : {d['out_of_bounds']}")
    print(f"  Penalty Strokes     : {d['penalty_strokes']}")

    # ── Putting ──────────────────────────────────────────────
    print("\n─" * 60)
    print("⛳  PUTTING ANALYSIS")
    print("─" * 60)
    p = result["putting_analysis"]
    print(f"  Total Putts         : {p['total_putts']}")
    print(f"  Avg Putts / Hole    : {p['average_putts_per_hole']}")
    print(f"  Three Putts         : {p['three_putts']}")
    print(f"  Three Putt Rate     : {p['three_putt_rate']}%")

    # ── Scoring ──────────────────────────────────────────────
    print("\n─" * 60)
    print("📊  SCORING ANALYSIS")
    print("─" * 60)
    s = result["scoring_analysis"]
    sign = "+" if s["score_to_par"] >= 0 else ""
    print(f"  Total Strokes       : {s['total_strokes']}")
    print(f"  Total Par           : {s['total_par']}")
    print(f"  Score to Par        : {sign}{s['score_to_par']}")
    print(f"  Birdies             : {s['birdies']}")
    print(f"  Pars                : {s['pars']}")
    print(f"  Bogeys              : {s['bogeys']}")
    print(f"  Double Bogey+       : {s['double_bogeys_or_worse']}")

    # ── Risk ─────────────────────────────────────────────────
    print("\n─" * 60)
    print("⚠️   RISK ANALYSIS")
    print("─" * 60)
    r = result["risk_analysis"]
    print(f"  Driving  : {r['driving_risk']}")
    print(f"  Putting  : {r['putting_risk']}")
    for line in r["scoring_risk"]:
        print(f"  Scoring  : {line}")
    print(f"\n  ► Overall Risk Level : {r['overall_risk'].upper()}")

    # ── Insights ─────────────────────────────────────────────
    print("\n─" * 60)
    print("💡  KEY INSIGHTS")
    print("─" * 60)
    for insight in result["insights"]:
        print(f"  • {insight}")

    # ── AI Analysis ──────────────────────────────────────────
    if result.get("detailed_analysis"):
        print("\n─" * 60)
        print("🔍  DETAILED AI ANALYSIS  (High Risk Detected)")
        print("─" * 60)
        det = result["detailed_analysis"]
        print(f"  Priority Area : {det['priority_area']}")
        print(f"  Reason        : {det['reason']}")
        print(f"\n  Recommendation:\n")
        print(det["recommendation"])

    elif result.get("overall_analysis"):
        print("\n─" * 60)
        print("📋  OVERALL AI ANALYSIS")
        print("─" * 60)
        print(result["overall_analysis"]["answer"])

    print("\n" + "=" * 60)
    print("                  Analysis Complete ✅")
    print("=" * 60)


if __name__ == "__main__":
    run_engine(round_id=1, course_id=1)
