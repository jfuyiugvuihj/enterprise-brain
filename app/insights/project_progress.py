"""Project tasks derived from explicit fields in already authorised project rows."""
from datetime import datetime
from hashlib import sha256
import json

import pandas as pd

_DONE = {'通过', '已通过', '已完成', '完成', '已关闭', '已验收', '已解决', '已办结', '验收通过'}
_PENDING = {'未完成', '未开始', '待处理', '未通过', '待复测', '待确认', '待整改', '待验收',
            '进行中', '处理中', '阻塞', '延期', '逾期', '待办', '未解决', '整改中', '待提交'}


def _time(text):
    try:
        return datetime.fromisoformat(text.replace('/', '-')).isoformat() if text else ''
    except ValueError:
        return ''


def _key(parts):
    return sha256(json.dumps(parts, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def project_items(frame, project, filename, version, revision):
    """Never merge distinct files or substitute a project manager for a task owner."""
    if frame.empty:
        return []
    groups = {}
    for row in frame.to_dict('records'):
        def read(*cols):
            return next((str(row[c]).strip() for c in cols
                         if c in row and pd.notna(row[c]) and str(row[c]).strip()), '')

        title = read('事项', '事项名称', '任务名称', '任务', '工作项', '待办事项')
        status = read('事项状态', '任务状态', '状态') if title else ''
        if not title and read('验收状态'):
            title, status = '交付验收', read('验收状态')
        if not title:
            continue
        number = read('事项编号', '任务编号')
        item = dict(title=title, number=number, status=status, owner=read('负责人', '责任人', '经办人'),
                    impact=read('影响验收', '是否影响验收', '验收影响'),
                    deadline=read('截止日期', '要求完成日期', '截止时间'),
                    dependency=read('依赖事项', '前置事项', '依赖', '前置条件'),
                    date=read('更新时间', '更新日期', '记录日期', '日期', '验收日期'))
        groups.setdefault(('id', number) if number else ('title', title), []).append(item)

    results = []
    for group, rows in groups.items():
        times = [_time(r['date']) for r in rows]
        latest = max(times) if all(times) else ''
        candidates = [r for r, t in zip(rows, times) if not latest or t == latest]
        item = candidates[0].copy()
        if any(any(r[k] != item[k] for k in item if k != 'date') for r in candidates):
            item.update(title=item['number'] or item['title'], status='记录不一致', owner='', impact='',
                        dependency='', deadline='', date='')
        status = item['status']
        state = 'done' if status in _DONE else 'pending' if status in _PENDING else 'unknown'
        item.update(state=state, project=project, filename=filename, version_id=version)
        if not item['deadline']:
            del item['deadline']
        item['key'] = _key([group, revision, item])
        results.append(item)
    return results


def finding_key(key, department):
    return _key(['project', key, department])

