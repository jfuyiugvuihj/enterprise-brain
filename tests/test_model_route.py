from app.common.model_route import needs_analysis


def test_tasks_choose_the_configured_analysis_route():
    assert not needs_analysis("你好")
    assert not needs_analysis("什么是销售额？")
    assert needs_analysis("请分析销售额下降的原因并比较两种方案")
    assert needs_analysis("按月份汇总", has_data=True)
    assert needs_analysis("这些呢", lane="report")
    assert needs_analysis("列出同比变化", lane="analysis")
    assert needs_analysis("比较两份合同并评估风险", documents=2)
    assert not needs_analysis("你好", lane="qa")


def test_rewrite_before_first_model_turn_is_not_a_completed_request():
    from app.trace.lifecycle import resolve_run_status

    state = ""
    for event, status, expected in (("stage.finished", "completed", "running"),
                                    ("request.started", "running", "running"),
                                    ("request.completed", "completed", "completed")):
        state, reason = resolve_run_status(run_id="ask", current_status=state, event_type=event, event_status=status)
        assert (state, reason) == (expected, "")
