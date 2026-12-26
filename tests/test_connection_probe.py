import pytest
from fastapi import HTTPException
from app.integrations.connections.targets import address


@pytest.mark.parametrize("target",["http://10.1.1.2", "https://localhost","https://127.0.0.1",
                                    "https://10.1.1.2/a","https://10.1.1.2:0","https://10.1.1.2?x"])
def test_only_internal_origins(target):
    with pytest.raises(HTTPException):
        address("ticket",target)
