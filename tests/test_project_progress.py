from pandas import DataFrame

from app.insights.project_progress import project_items, finding_key
from app.knowledge_graph.project_business import project_rows


def items(rows, version='a:v1', revision=0):
    frame = DataFrame([{'项目编号': 'CC-304', **row} for row in rows])
    return project_items(project_rows(frame, 'CC-304'), 'CC-304', '进度.csv', version, revision)


def test_latest_acceptance_is_not_an_outstanding_task():
    rows = items([{'日期': '2026-12-03', '验收状态': '通过'},
                  {'日期': '2026-11-20', '验收状态': '待整改'},
                  {'日期': '2026-12-05', '项目编号': 'CC-305', '验收状态': '待整改'}])
    assert len(rows) == 1 and rows[0]['state'] == 'done'
    assert not rows[0]['owner'] and not rows[0]['impact']


def test_same_title_different_ids_and_conflicting_assignments():
    row = {'事项': '复测', '事项编号': 'A', '状态': '待复测', '负责人': '甲', '日期': '2026-12-01'}
    for date in ('2026-12-01', '', '未知'):
        conflict, pending = items([row, {**row, '日期': date, '负责人': '乙'},
                                   {**row, '事项编号': 'B', '前置条件': '设备恢复', '影响验收': '是'}])
        assert conflict['state'] == 'unknown' and not conflict['owner']
        assert (pending['state'], pending['dependency'], pending['impact']) == ('pending', '设备恢复', '是')


def test_receipt_bound_to_visible_facts_version_mapping_and_department():
    task = {'事项': '复测', '状态': '进行中'}
    key = items([task])[0]['key']
    assert items([task, task])[0]['key'] == key
    assert items([{**task, '负责人': '吴明'}])[0]['key'] != key
    assert items([task], 'a:v2')[0]['key'] != key
    assert items([task], revision=1)[0]['key'] != key
    assert finding_key(key, '甲') != finding_key(key, '乙')

