"""Choose the inference tier without changing the planner's tool permissions."""
import re


# A qualitative risk assessment can require reasoning without any numeric
# operation. Do not send it to a spreadsheet worker just to get a stronger model.
_REASONING = re.compile(
    r"(?:深入|深度|详细|全面|综合|逐项|逐步|分步|严谨)(?:地)?(?:分析|推理|论证|评估|推导|推演)"
    r"|(?:分析|评估|权衡|论证|推演)[^。！？\n]{0,100}(?:风险|利弊|优缺点|可行性|根因|影响|对策)"
    r"|(?:风险|根因|可行性|利弊)(?:分析|评估|推演)"
)
_SIMPLE = re.compile(r"什么是|是什么意思|如何定义|(?:无需|不用|不必|不要|避免)(?:再|做|进行)?(?:深入|深度|详细|分析|推演|推理)")


def needs_analysis(question: str, *, lane="", has_data=False, documents=0) -> bool:
    if has_data or documents > 1 or lane in {"analysis", "report"}:
        return True
    from app.agents.nodes import LANE_QA, resolve_turn_lane

    if resolve_turn_lane(question, lane).lane != LANE_QA:
        return True
    return reasoning_request(question)


def reasoning_request(question: str) -> bool:
    return any(_REASONING.search(part) and not _SIMPLE.search(part)
               for part in re.split(r"[。！？；\n]", question))
