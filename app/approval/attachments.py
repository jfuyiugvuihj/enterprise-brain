"""Private expense receipts. Drafts belong to their uploader until submission."""
from io import BytesIO
from pathlib import PurePath
from uuid import uuid4

from app.common import job_roles

MAX_BYTES = 10 * 1024 * 1024
TYPES = {'.png': 'image/png', '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg', '.pdf': 'application/pdf'}


def validate(name, data):
    from PIL import Image
    from pdfminer.pdfdocument import PDFDocument
    from pdfminer.pdfparser import PDFParser

    if not name or len(name) > 200 or any(ord(ch) < 32 or ch in '/\\' for ch in name):
        raise ValueError('请使用不含路径的文件名，最多 200 个字。')
    if not 0 < len(data) <= MAX_BYTES:
        raise ValueError('请上传有内容且不超过 10 MB 的文件。')
    mime = TYPES.get(PurePath(name).suffix.lower())
    if not mime:
        raise ValueError('仅支持 JPG、PNG 图片或 PDF 文件。')
    try:
        if mime == 'application/pdf':
            if not data.startswith(b'%PDF-') or b'%%EOF' not in data[-1024:]:
                raise ValueError
            doc = PDFDocument(PDFParser(BytesIO(data)), fallback=False)
            if doc.encryption or 'Pages' not in doc.catalog:
                raise ValueError
        else:
            with Image.open(BytesIO(data), formats=['JPEG', 'PNG']) as image:
                if image.get_format_mimetype() != mime or image.width * image.height > 25000000:
                    raise ValueError
                image.verify()
            with Image.open(BytesIO(data), formats=['JPEG', 'PNG']) as image:
                image.load()
    except Exception as exc:
        raise ValueError('文件无法打开。请使用格式正确、未加密的 PDF 或 2500 万像素以内的图片。') from exc
    return mime


def stage(actor, name, data):
    from app.approval.workflow import _actor
    mime = validate(name, data)
    with job_roles.connection() as conn:
        user = _actor(conn, actor)
        conn.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", ('expense-files:' + str(user['id']),))
        conn.execute("""DELETE FROM expense_attachments WHERE owner_id=%s AND request_id IS NULL
                        AND created_at < now() - interval '24 hours'""", (user['id'],))
        count = conn.execute("""SELECT count(*) AS n FROM expense_attachments
                                WHERE owner_id=%s AND request_id IS NULL""", (user['id'],)).fetchone()
        if count['n'] >= 25:
            raise ValueError('临时文件过多，请移除不用的材料或在 24 小时后再试。')
        return conn.execute("""INSERT INTO expense_attachments (id,owner_id,filename,mime,content)
                               VALUES (%s,%s,%s,%s,%s)
                               RETURNING id,filename,mime,octet_length(content) AS size""",
                            (uuid4().hex, user['id'], name, mime, data)).fetchone()


def remove(actor, file_id):
    from app.approval.workflow import _actor
    with job_roles.connection() as conn:
        user = _actor(conn, actor)
        if not conn.execute("""DELETE FROM expense_attachments WHERE id=%s AND owner_id=%s
                               AND request_id IS NULL""", (file_id, user['id'])).rowcount:
            raise job_roles.Missing('这份临时材料已不可移除。')


def bind(conn, owner, request_id, ids):
    if len(ids) > 5 or len(set(ids)) != len(ids):
        raise ValueError('每张单据最多上传 5 份不同材料。')
    for index, file_id in enumerate(ids, 1):
        if not conn.execute("""UPDATE expense_attachments SET request_id=%s,position=%s
                              WHERE id=%s AND owner_id=%s AND request_id IS NULL
                              AND created_at >= now() - interval '24 hours'""",
                            (request_id, index, file_id, owner)).rowcount:
            raise ValueError('有材料已过期或不可用，请移除后重新上传。')


def read(actor, request_id, file_id=None):
    from app.approval.workflow import _actor, _eligible, _lock_grants
    with job_roles.connection() as conn:
        _lock_grants(conn)
        user = _actor(conn, actor)
        row = conn.execute("""SELECT applicant_id,status,current_step,steps,department
                              FROM expense_workflow_requests WHERE id=%s FOR SHARE""", (request_id,)).fetchone()
        if not row or (user['id'] != row['applicant_id'] and not (
            row['status'] == 'pending' and _eligible(user, row['steps'][row['current_step'] - 1], row['department'])
        )):
            raise job_roles.Missing('当前无法查看这张单据的材料。')
        if file_id is None:
            return conn.execute("""SELECT id,filename,mime,octet_length(content) AS size
                                   FROM expense_attachments WHERE request_id=%s ORDER BY position""",
                                (request_id,)).fetchall()
        item = conn.execute("""SELECT filename,mime,content FROM expense_attachments
                               WHERE request_id=%s AND id=%s""", (request_id, file_id)).fetchone()
        if not item:
            raise job_roles.Missing('当前无法查看这份材料。')
        return item
