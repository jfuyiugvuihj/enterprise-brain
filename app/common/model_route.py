"""Use the same task classification as the planner, without a second LLM call."""


def needs_analysis(question: str, *, lane="", has_data=False, documents=0) -> bool:
    if has_data or documents > 1 or lane in {"analysis", "report"}:
        return True
    from app.agents.nodes import LANE_QA, resolve_turn_lane

    return resolve_turn_lane(question, lane).lane != LANE_QA
