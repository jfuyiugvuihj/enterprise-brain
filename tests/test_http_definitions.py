import json
import pytest

from app.integrations.connectors.http_import import parse_spec
from app.integrations.connectors.http_transport import validate_operation


def test_import_local_reference():
    op = parse_spec("""openapi: 3.1.0
paths:
  /items/{id}:
    get:
      parameters:
        - {name: id, in: path, required: true, schema: {type: string}}
      responses:
        '200':
          content:
            application/json:
              schema: {$ref: '#/components/schemas/Order'}
components:
  schemas:
    Order:
      type: object
      properties:
        code: {type: string}
""")[0]
    assert op["outputs"][0]["from"] == "body.code"
    assert op["inputs"][0]["to"] == "path.id"
    assert not op["write"]


@pytest.mark.parametrize("key", ["token", "authorization", "password", "secret"])
def test_no_secrets(key):
    with pytest.raises(ValueError):
        parse_spec(
            '{"method":"get","path":"/orders","response":{"' + key + '":"test"}}'
        )


@pytest.mark.parametrize("route", ["//evil", "/a/%2e%2e", "/a/../b", "/a?next=evil"])
def test_fixed_paths(route):
    with pytest.raises(ValueError):
        validate_operation(dict(method="GET", path=route))


def test_parse_openapi_json_and_reject_credentials():
    spec = {
        "openapi": "3.0.3",
        "paths": {
            "/orders/{id}": {
                "get": {
                    "operationId": "getOrder",
                    "parameters": [
                        {
                            "name": "id",
                            "in": "path",
                            "required": True,
                            "schema": {"type": "string"},
                        }
                    ],
                    "responses": {
                        "200": {
                            "content": {
                                "application/json": {
                                    "schema": {
                                        "type": "object",
                                        "properties": {"number": {"type": "string"}},
                                    }
                                }
                            }
                        }
                    },
                    "x-sample": {"number": "SO-1", "token": "secret-value"},
                }
            }
        },
    }
    with pytest.raises(ValueError, match="OpenAPI 3"):
        parse_spec(json.dumps(spec))
    op = spec["paths"]["/orders/{id}"]["get"]
    del op["x-sample"]
    op["summary"] = "查询订单"
    result = parse_spec(json.dumps(spec))[0]
    assert result["name"] == "查询订单"
    assert result["method"] == "GET"
    assert result["path"] == "/orders/{id}"
    assert result["inputs"] == [{"to": "path.id", "type": "string", "required": True}]
    assert result["outputs"][0]["as"] == "number"


def test_no_readable_response_in_yaml():
    pytest.importorskip("yaml")
    text = "openapi: 3.1.0\npaths:\n  /health:\n    get:\n      summary: Health\n      responses:\n        '200': {}\n"
    with pytest.raises(ValueError, match="OpenAPI 3"):
        parse_spec(text)


def test_reject_non_openapi():
    with pytest.raises(ValueError, match="OpenAPI 3"):
        parse_spec('{"paths":{}}')


def test_erp_help_requires_complete_sales_permissions():
    from app.integrations.workflows.setup import matches_target

    order = dict(id="order", path="/json/2/sale.order.line/read", method="POST",
                 write=False, inputs=[], outputs=[{"from": "body.item", "level": 2}])
    stock = dict(order, id="stock", path="/json/2/product.product/read")
    purchase = dict(order, id="purchase", write=True, path="/api/index.php/supplierorders")
    graph = dict(steps=[order, stock, purchase])
    lookup = dict(path=order["path"], method="POST", write=False,
                  fields=["body.item"], levels={"body.item": 2})
    config = dict(permissions=[lookup])
    target = dict(config=config)
    assert not matches_target(graph, target)
    config["permissions"].append(dict(lookup, path=stock["path"], levels={}))
    assert not matches_target(graph, target)
    config["permissions"][1]["levels"] = lookup["levels"]
    assert matches_target(graph, target)
    config["permissions"][1]["constants"] = {"query.warehouse": "other"}
    assert not matches_target(graph, target)
