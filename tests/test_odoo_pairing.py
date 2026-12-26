"""Two isolated Odoo 18 instances using the installed add-on and a trusted HTTPS gateway."""
import json
import os
import subprocess
import pytest
from test_connection_registry import client

pytestmark = pytest.mark.skipif(os.getenv("EB_ODOO_LAB")!="ucerp", reason="isolated Odoo pair required")


def invoke(db, app_id, code):
    script = """
import json
from odoo.exceptions import UserError
product=env['product.product'].search([('default_code','=','BUS')],limit=1)
prefs=env['res.config.settings'].create(dict(company_id=env.company.id,brain_enabled=True,
    brain_url='https://brainlocal',brain_application=app,brain_category=product.id,
    brain_secret_ref='LAB',brain_trigger='all',brain_writeback='sheet',brain_pair_code=code))
try:
    prefs.action_brain_pair()
except UserError:
    print('DENIED')
else:
    cfg=json.loads(env['ir.config_parameter'].sudo().get_param(prefs._brain_key()))
    assert cfg['trigger']=='submit' and cfg['writeback']=='lines'
    assert '18.0.4.0.0' in prefs.get_values()['brain_pair_status']
    assert not prefs.brain_pair_code
    env.cr.commit()
    print('PAIRED')
"""
    r=subprocess.run(["docker","exec","-i","ucerp-"+db+"-1","bash","-c",
        'odoo shell --no-http -d "$0" --db_host=db --db_user=odoo --db_password="$POSTGRES_PASSWORD" --log-level=error',db],
        input="app,code="+repr((app_id,code))+"\n"+script,capture_output=True,text=True,timeout=50)
    if r.returncode:
        pytest.fail("Odoo shell failed: "+r.stderr[-350:].replace(code,"[hidden]"))
    return r.stdout.strip().splitlines()[-1]


def test_company_once():
    s,url=client("deliveryadmin")
    app=next(i for i in s.get(url+"apps",timeout=10).json()["applications"] if i["app_name"]=="内网费用")
    for db,other in (("alpha","beta"),("beta","alpha")):
        uid=subprocess.check_output(["docker","exec","ucerp-db-1","psql","-U","odoo","-d",db,"-Atc",
            "select value from ir_config_parameter where key='database.uuid'"],text=True).strip()
        data=dict(database=uid,company=1,name="My Company",app_id=app["app_id"],city_code="BUS",
                  trigger="submit",writeback="lines",department="财务部")
        r=s.post(url+"apps/odoo",json=data,timeout=10)
        r.raise_for_status()
        code=r.json()["code"]
        assert invoke(other,app["app_id"],code)=="DENIED"
        assert invoke(db,app["app_id"],code)=="PAIRED"
        assert invoke(db,app["app_id"],code)=="DENIED"
        rows=s.get(url+"apps/odoo",timeout=10)
        assert code not in rows.text and rows.json()["items"][0]["handshake_at"]
