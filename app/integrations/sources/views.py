"""Department-approved ledgers. Only server-managed files describe a source."""
from dataclasses import dataclass
from datetime import date, datetime, timezone
from decimal import Decimal, localcontext
from ipaddress import IPv4Address, IPv4Network
import json
import os
from pathlib import Path
import re

from . import mysql, postgres


_NETWORKS = tuple(map(IPv4Network, ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "127.0.0.0/8")))
_ENGINES = {"postgres": postgres, "mysql": mysql}


@dataclass(frozen=True)
class Source:
    key: str
    name: str
    department: str
    engine: str
    host: str
    port: int
    database: str
    user: str
    revision: int = 0
    app_id: str = ""

    def __post_init__(self):
        if (any(not isinstance(s, str) or not re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]{0,62}", s)
                for s in (self.key, self.database, self.user))
                or any(not isinstance(s, str) or not s.strip() or s != s.strip()
                       or len(s) > 100 or not s.isprintable() for s in (self.name, self.department))
                or self.engine not in _ENGINES
                or type(self.port) is not int or not 1 <= self.port <= 65535
                or not isinstance(self.host, str)
                or not any(IPv4Address(self.host) in network for network in _NETWORKS)):
            raise ValueError("invalid ledger source")


def configured() -> dict[str, Source]:
    from app.integrations.connections.store import live
    from app.integrations.connections.targets import address
    from app.integrations.connections.legacy import filtered
    result=filtered(legacy(),"ledger")
    for row in live(["postgres","mysql"]):
        c=row["config"]
        key=row["binding_id"]
        u=address(c["kind"],c["target"])
        if key in result:
            raise ValueError("duplicate ledger source")
        result[key]=Source(key,c["name"],c["department"],c["kind"],u.hostname,u.port,
                           c["database"],c["user"],row["revision"],c["app_id"])
    return result


def legacy() -> dict[str, Source]:
    path = os.getenv("EB_LEDGER_VIEWS")
    if not path:
        return {}
    records = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    if not isinstance(records, list):
        raise ValueError("expected ledger sources")
    sources = {}
    for record in records:
        try:
            spec = Source(**record)
        except TypeError:
            raise ValueError("invalid ledger fields") from None
        if spec.key in sources:
            raise ValueError("duplicate ledger source")
        sources[spec.key] = spec
    return sources


def query(spec: Source, department: str, start: date, end: date) -> dict:
    if department != spec.department or configured().get(spec.key) != spec:
        raise PermissionError("ledger not authorized")
    if type(start) is not date or type(end) is not date or not 0 <= (end - start).days < 366:
        raise ValueError("invalid ledger period")

    if spec.revision:
        from app.integrations.connections.store import get_secret,success
        from app.integrations.connections.targets import trust
        ca=trust(spec.engine,f"{spec.engine}://{spec.host}:{spec.port}")
        password=get_secret(spec.key,spec.revision)
    else:
        folder = Path(os.environ["EB_LEDGER_VIEWS"]).parent
        ca = str(folder / f"{spec.key}.crt")
        password = (folder / f"{spec.key}.password").read_text(encoding="utf-8").rstrip("\r\n")
    if not password:
        raise PermissionError("ledger credential unavailable")
    as_of = datetime.now(timezone.utc).isoformat()
    data = _ENGINES[spec.engine].read(spec, password, ca, start, end)
    if configured().get(spec.key) != spec:
        raise PermissionError("ledger access changed")

    if spec.revision:
        success(spec.key,spec.revision)
    rows = []
    total = None
    count = 0
    with localcontext() as ctx:
        ctx.prec = 80
        for day, scope, currency, amount, n in data:
            if (scope != department or currency != "CNY" or type(day) is not date
                    or not start <= day <= end or rows and rows[-1]["date"] >= day.isoformat()
                    or type(n) is not int or n < 1):
                raise ValueError("inconsistent ledger result")
            if amount is not None:
                if (not isinstance(amount, Decimal) or not amount.is_finite()
                        or amount.adjusted() >= 65 or amount != amount.quantize(Decimal(".01"))):
                    raise ValueError("invalid ledger amount")
                total = amount if total is None else total + amount
            count += n
            rows.append({"date": day.isoformat(), "count": n,
                         "amount": None if amount is None else format(amount, ".2f")})
    return {"rows": rows, "total": None if total is None else format(total, ".2f"),
            "currency": "CNY", "count": count, "as_of": as_of}
