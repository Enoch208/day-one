from datetime import date
from html import escape

from fastapi import HTTPException

from app.orchestrator.fixture import PROFILE


def svg(projection, card=False):
    if projection["schema"] != "owned-calculator-replay-v1" or projection["profile"] != PROFILE:
        raise HTTPException(404, "Artwork unavailable", headers={"Cache-Control": "no-store"})
    day = date.fromisoformat(projection["measured_date"]).isoformat()
    baseline = {"PASS": "Baseline passed", "FAIL": "Baseline failed"}[projection["baseline"]["status"]]
    experiment = projection["experiment"]
    repair = " · repair verified" if experiment and experiment["verdict"] == "VERIFIED_REPAIR" else ""
    outcome = baseline + repair
    context = f"{PROFILE} · {day}"
    label = f"Day One · Owned calculator fixture · {outcome} · {context}"
    if card:
        width, height = 548, 190
        lines = [(22, 34, 17, "Day One"), (22, 72, 28, "Owned calculator fixture"),
                 (22, 121, 22, outcome), (22, 161, 15, context)]
    else:
        width, height = 500, 52
        lines = [(12, 20, 14, "Day One · Owned calculator fixture"), (12, 40, 13, f"{outcome} · {context}")]
    text = "".join(
        f'<text x="{x}" y="{y}" font-size="{size}" fill="#f3f7f4">{escape(line)}</text>'
        for x, y, size, line in lines
    )
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
            f'viewBox="0 0 {width} {height}" role="img" aria-labelledby="title"><title id="title">{escape(label)}</title>'
            f'<rect width="{width}" height="{height}" rx="6" fill="#20372e"/>'
            f'<g font-family="Arial, sans-serif">{text}</g></svg>')
