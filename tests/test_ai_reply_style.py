import json

from shared.contracts import ToolResult
from services.agent.grounding import build_grounding, render_grounded_answer
from tests.test_ai_evidence_guard import evidence


def test_dns_reply_groups_repeated_errors_and_keeps_details_in_evidence():
    results = [ToolResult(name=name, ok=False, simulated=False, data={
        'error_code':'DNS_RESOLUTION_FAILED', 'dns_reason':'EAI_NONAME',
        'measured_at':'2026-12-03T14:05:10+00:00'}) for name in ('dns_lookup', 'check_port')]
    grounding = build_grounding(evidence(), results)
    answer = render_grounded_answer('{"observations":[],"next_steps":[]}', grounding)
    assert 'DNS' in answer and 'HTTPS' in answer
    assert '2 phép chẩn đoán' in answer
    assert 'Sự cố #5' in answer and 'chưa ghi nhận phục hồi' in answer
    assert 'Kiểm tra lại tên miền' in answer
    assert len(answer) < 900
    assert len(answer.split('\n\n')) <= 3
    for technical in ('[check-', '[tool-', '[incident-', 'device-17', 'DNS_RESOLUTION_FAILED', 'EAI_NONAME', 'monitoring.probe', 'PostgreSQL'):
        assert technical not in answer
    # The short reply does not discard the auditable source records.
    assert 'DNS_RESOLUTION_FAILED' in grounding['observations']['check-42']
    assert 'EAI_NONAME' in grounding['observations']['tool-1']


def test_different_dns_outcomes_are_not_merged_or_claimed_as_recovery():
    result = ToolResult(name='dns_lookup', ok=True, simulated=False, data={'address_count':2})
    grounding = build_grounding(evidence(), [result])
    answer = render_grounded_answer(json.dumps({'observations':['tool-1'], 'next_steps':[]}), grounding)
    assert 'thất bại' in answer
    assert 'phân giải thành công' in answer
    assert 'khác nguồn hoặc thời điểm' in answer
    assert 'đã phục hồi' not in answer


def test_execution_problem_does_not_turn_into_a_dns_failure_in_short_reply():
    result = ToolResult(name='dns_lookup', ok=False, simulated=False,
                       data={'error_code':'MCP_CONNECTION_ERROR'})
    grounding = build_grounding({}, [result])
    answer = render_grounded_answer('{"observations":[],"next_steps":[]}', grounding)
    assert 'chưa thực thi được' in answer
    assert 'không phân giải được tên miền' not in answer


def test_successful_saved_check_does_not_hide_new_live_failure():
    current = evidence()
    current['selected_device']['checks'][0].update(ok=True, error_code=None)
    result = ToolResult(name='dns_lookup', ok=False, simulated=False,
                        data={'error_code':'DNS_RESOLUTION_FAILED'})
    grounding = build_grounding(current, [result])
    answer = render_grounded_answer('{"observations":[],"next_steps":[]}', grounding)
    assert 'thành công' in answer and 'thất bại' in answer
    assert 'khác nguồn hoặc thời điểm' in answer
    assert 'Chưa đủ bằng chứng' in answer
