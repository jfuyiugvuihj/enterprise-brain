import pytest

from app.integrations.connectors.http_mapping import extract_fields, map_fields


def test_supplier_items_and_price():
    cols = extract_fields(
        [
            {"as": "code", "from": "body.items[].sku"},
            {"as": "price", "from": "body.items[].cents", "type": "integer"},
        ],
        {"items": [{"sku": "0018", "cents": "12345"}, {"sku": "0100", "cents": "1"}]},
    )
    r = map_fields(
        [
            {"to": "body.lines[].code", "from": "order.code"},
            {
                "to": "body.lines[].amount",
                "from": "order.price",
                "op": "scale",
                "factor": "0.01",
                "type": "money",
            },
        ],
        {"order": cols},
    )
    assert r == {
        "body": {
            "lines": [
                {"code": "0018", "amount": "123.45"},
                {"code": "0100", "amount": "0.01"},
            ]
        }
    }


def test_missing_and_null_are_distinct():
    rows = [
        {
            "to": "body.value",
            "from": "order.value",
            "default": "none",
            "required": False,
        }
    ]
    assert map_fields(rows, {"order": {}})["body"]["value"] == "none"
    assert map_fields(rows, {"order": {"value": None}})["body"]["value"] is None


@pytest.mark.parametrize("value", ["0.001", "NaN", "1E+1000"])
def test_invalid_money(value):
    with pytest.raises(ValueError):
        map_fields(
            [{"to": "body.value", "from": "order.value", "type": "money"}],
            {"order": {"value": value}},
        )


def test_no_cross_line_mapping():
    with pytest.raises(ValueError):
        map_fields(
            [
                {"to": "body.items[].sku", "from": "a.sku"},
                {"to": "body.items[].quantity", "from": "a.quantity"},
            ],
            {"a": {"sku": ["0018", "0021"], "quantity": [1]}},
        )
