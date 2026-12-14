import pandas as pd
import pytest

from app.common import auth, department_directory, department_memberships, job_roles
from app.common.identity import Principal
from app.common.rbac import filter_dataframe_rows
from test_alert_scan_scope import alert_pg


def test_row_filter_uses_only_explicitly_assigned_departments():
    frame = pd.DataFrame({'部门': ['east', 'west', 'other', None], '金额': [120, 280, 900, 1000]})
    visible = filter_dataframe_rows(frame, 'staff', 'east', department_ids=['west'])
    assert visible['金额'].tolist() == [120, 280]
    assert filter_dataframe_rows(frame, 'staff', 'east')['金额'].tolist() == [120]


def test_mapped_rows_use_both_departments_and_keep_file_grants():
    frame = pd.DataFrame({'门店代码': ['east', 'west', 'other'], '金额': [120, 280, 900]})
    mapping = {'column': '门店代码', 'values': {value: value for value in ('east', 'west', 'other')},
               'dataset_departments': {'west', 'other'}}
    visible = filter_dataframe_rows(frame, 'staff', 'east', department_ids=['west'], dept_mapping=mapping)
    assert visible['金额'].tolist() == [280]


def test_membership_writes_replace_scope_and_invalidate_old_credentials(alert_pg, monkeypatch):
    monkeypatch.setattr(auth, '_using_memory_store', lambda: False)
    monkeypatch.setattr(auth, '_get_conn', alert_pg)
    monkeypatch.setattr(department_directory, 'list_departments', lambda: [
        {'key': 'east', 'name': '东区'}, {'key': 'west', 'name': '西区'},
    ])
    with alert_pg() as conn:
        conn.execute("INSERT INTO users (username,password_hash,role,department) VALUES "
                     "('membership-admin','fixture','admin','east'),('membership-employee','fixture','staff','east')")
    actor = Principal.from_user({'username': 'membership-admin', 'role': 'admin'})
    changed, before = department_memberships.assign('membership-employee', ['east', 'west'], 0, actor)
    assert before == [] and changed['department_ids'] == ['west']
    account = auth.get_user('membership-employee')
    assert Principal.from_user(account).department_ids == ['west']
    assert not auth.token_matches_user({'auth_version': 0}, account)
    with pytest.raises(job_roles.Conflict):
        department_memberships.assign('membership-employee', [], 0, actor)
    with pytest.raises(ValueError, match='兼任部门'):
        department_memberships.assign('membership-employee', ['unknown'], changed['auth_version'], actor)
    department_memberships.assign('membership-employee', [], changed['auth_version'], actor)
    assert auth.get_user('membership-employee')['department_ids'] == []
