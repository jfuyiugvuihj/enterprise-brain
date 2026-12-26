"""Small declarative, scalar-only transformations. Never evaluate expressions."""

import re
from datetime import datetime
from decimal import Decimal, localcontext
from itertools import repeat
from zoneinfo import ZoneInfo

MISSING = object()


def lookup(obj, path):
    if not isinstance(path, str) or not re.fullmatch(
        r"[\w-]+(?:\[\])?(?:\.[\w-]+(?:\[\])?){0,11}", path
    ):
        raise ValueError("请检查字段路径。")
    head, _, tail = path.partition(".")
    v = obj.get(head.removesuffix("[]"), MISSING) if isinstance(obj, dict) else MISSING
    if (
        isinstance(obj, list)
        and head.isdecimal()
        and len(head) < 6
        and int(head) < len(obj)
    ):
        v = obj[int(head)]
    if head.endswith("[]"):
        if not isinstance(v, list) or len(v) > 200:
            raise ValueError("请检查明细列表，单次最多 200 行。")
        return [lookup(i, tail) if tail else i for i in v]
    return lookup(v, tail) if tail else v


def number(x):
    d = Decimal(str(x))
    if not d.is_finite() or abs(d) > Decimal("1e18") or d.as_tuple().exponent < -12:
        raise ValueError("数值超出范围或小数位过多。")
    return d


def convert(r, values):
    x = values[0]
    if x is MISSING:
        if "default" not in r:
            if r.get("required", True):
                raise ValueError("找不到必填字段，请重新选择来源。")
            return MISSING
        x = r["default"]
    if x is None or x == "":
        if r.get("required", True):
            raise ValueError("必填字段为空。")
        return x
    if isinstance(x, (list, dict)) or len(str(x)) > 2048:
        raise ValueError("请选择具体字段，不能传送整条记录。")
    op = r.get("op") or "copy"
    if op in ("subtract", "add", "multiply", "divide"):
        a, b = number(x), number(values[1])
        if op == "divide" and not b:
            raise ValueError("除数不能为零。")
        x = {
            "subtract": lambda: a - b,
            "add": lambda: a + b,
            "multiply": lambda: a * b,
            "divide": lambda: a / b,
        }[op]()
    elif op == "enum":
        x = r["options"][str(x)]
    elif op == "date":
        d = datetime.fromisoformat(str(x))
        if not d.tzinfo:
            raise ValueError("时间缺少时区。")
        x = d.astimezone(ZoneInfo(r.get("timezone", "Asia/Shanghai"))).isoformat()
    elif op == "scale":
        x = number(x) * number(r["factor"])
    elif op != "copy":
        raise ValueError("不支持此转换。")
    kind = r.get("type", "string")
    if kind == "string":
        return str(x)
    if kind == "boolean":
        if type(x) is bool:
            return x
        raise ValueError("请选择是或否。")
    d = number(x)
    if kind == "money":
        if d != d.quantize(Decimal(".01")):
            raise ValueError("金额超过两位小数，请核对单位。")
        return format(d, ".2f")
    if d == int(d):
        return int(d)
    if kind != "number" or Decimal(str(float(d))) != d:
        raise ValueError("数值转换会损失精度。")
    return float(d)


def assign(dest, path, value):
    head, _, tail = path.partition(".")
    # A bounded positional array may contain another array of structured fields.
    nested = re.fullmatch(r"([A-Za-z_][\w-]*)\[([0-9]{1,2})\]\[([0-9]{1,2})\]",head)
    if nested:
        key,i,j=nested[1],int(nested[2]),int(nested[3])
        if key in ("__proto__", "prototype", "constructor"):
            raise ValueError("目标字段名无效。")
        rows=dest.setdefault(key,[])
        if not isinstance(rows,list) or i>len(rows):
            raise ValueError("明细行顺序有误。")
        if i==len(rows):
            rows.append([])
        assign({"row":rows[i]},f"row[{j}]"+("."+tail if tail else ""),value)
        return
    index = re.fullmatch(r"([A-Za-z_][\w-]*)\[(0|[1-9][0-9]?)\]", head)
    if index:
        name, n = index[1], int(index[2])
        if name in ("__proto__", "prototype", "constructor"):
            raise ValueError("目标字段名无效。")
        items = dest.setdefault(name, [])
        if not isinstance(items,list) or n > len(items):
            raise ValueError("请从第一行开始按顺序填写明细。")
        if n == len(items):
            items.append({} if tail else value)
        elif not tail:
            raise ValueError("目标字段重复。")
        if tail:
            if not isinstance(items[n],dict):
                raise ValueError("明细行格式不一致。")
            assign(items[n],tail,value)
        return
    if not re.fullmatch(r"[\w-]+(?:\[\])?", head) or head in (
        "__proto__",
        "prototype",
        "constructor",
    ):
        raise ValueError("目标字段名无效。")
    if head.endswith("[]"):
        if not isinstance(value, list) or not tail:
            raise ValueError("请选择需要逐行对应的明细。")
        rows = dest.setdefault(head[:-2], [{} for _ in value])
        for item, v in zip(rows, value, strict=True):
            assign(item, tail, v)
    elif tail:
        assign(dest.setdefault(head, {}), tail, value)
    elif head in dest:
        raise ValueError("目标字段重复。")
    else:
        dest[head] = value


def map_fields(rows, context):
    result = {}
    for row in rows:
        dest = row["to"]
        try:
            if row.get("op")=="fixed":
                row=dict(row,op="copy")
                args=[row["options"]["value"]]
            else:
                args = [lookup(context,k) for k in (row.get("args") or [row.get("from")])]
            sizes = {len(v) for v in args if isinstance(v, list)}
            if len(sizes) > 1:
                raise ValueError("两组明细行数不一致。")
            with localcontext() as ctx:
                ctx.prec = 48
                v = (
                    [
                        convert(row, x)
                        for x in zip(
                            *(a if isinstance(a, list) else repeat(a) for a in args)
                        )
                    ]
                    if sizes
                    else convert(row, args)
                )
            if v is not MISSING:
                assign(result, dest, v)
        except ValueError as e:
            raise ValueError(f"{dest} 对应失败，请检查字段和单位。{e}") from None
        except (ArithmeticError, LookupError, TypeError, AttributeError):
            raise ValueError(f"{dest} 对应失败，请检查类型和计算参数。") from None
    return result


def extract_fields(rows, payload):
    return map_fields([dict(row, to=row["as"]) for row in rows], {"body": payload})
