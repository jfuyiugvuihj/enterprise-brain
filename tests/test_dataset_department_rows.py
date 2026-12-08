import pandas as pd

from app.common.rbac import filter_dataframe_rows_with_scope
from app.common.identity import Principal
from app.insights.alert_evidence import calculate_finding


def test_custom_column_can_only_show_rows_mapped_to_the_current_department():
    frame = pd.DataFrame({'门店代码': ['EAST', 'WEST', 'UNKNOWN', None], '金额': [120, 280, 900, 1000]})
    mapping = {'column': '门店代码', 'values': {'EAST': 'dept-east', 'WEST': 'dept-west'}}

    for dept, expected in [('dept-east', [120]), ('dept-west', [280]), ('dept-third', [])]:
        visible, scope = filter_dataframe_rows_with_scope(frame, 'staff', dept, dept_mapping=mapping)
        assert visible['金额'].tolist() == expected
        assert scope['department_column'] == '门店代码'

    missing_column, _ = filter_dataframe_rows_with_scope(frame[['金额']], 'staff', 'dept-east', dept_mapping=mapping)
    assert missing_column.empty


def test_successor_waiting_for_mapping_blocks_even_legacy_department_columns():
    frame = pd.DataFrame({'部门': ['dept-east'], '金额': [120]})
    visible, info = filter_dataframe_rows_with_scope(frame, 'manager', 'dept-east', dept_mapping={})
    assert visible.empty
    assert info['reason_code'] == 'authorization_unavailable'


def test_alert_uses_the_same_department_rows_as_preview():
    frame = pd.DataFrame({'门店代码': ['EAST', 'WEST', 'UNKNOWN'], '金额': [120, 280, 900]})
    mapping = {'column': '门店代码', 'values': {'EAST': 'dept-east', 'WEST': 'dept-west'}, 'revision': 1}
    for name, amount in [('dept-east', 120), ('dept-west', 280)]:
        principal = Principal.from_user({'username': name, 'role': 'manager', 'department': name})
        report = calculate_finding(frame, {'id': 7, 'metric': '金额', 'op': 'gt', 'threshold': 100},
            filename='stores.csv', dataset_id='stores', version_id='store-version', sha256='test-digest',
            principal=principal, dept_mapping=mapping)
        assert report['current'] == amount
        assert report['rows'] == 1
        assert report['department_mapping_revision'] == 1
