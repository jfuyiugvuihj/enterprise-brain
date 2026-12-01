"""R236 T2：热集口径键的首轴改读 `read_backend()`，与读路径同源。

R231 把读路径、版本台账出料、publication 落账三处收成同一个 `read_backend()`，唯独
`hot_index.current_scope_key()` 的首轴还裸读常量 `INDEX_BACKEND`（app/rag/hot_index.py:675、
:678）。env 钩子只长在 `read_backend()` 上 ⇒ `INDEX_BACKEND=pgvector` 合闸那一刻，读路径答
pgvector、热集键仍写 chroma。今天不出错（切读态下热集整层让路，`retriever._hot_hits` 在
app/rag/retriever.py:1129 直接 return None），但它是 R231 明写的种子，本单按交回单反引。

热集和索引发布采用同一组配置用例。默认与有效配置使用 PGVector，过期或非法配置明确拒绝。
再加一枚 AST 棘轮：`app/rag/hot_index.py` 里不许再有裸读 `INDEX_BACKEND` 的地方，
而 `current_scope_key` 必须**真的在调用** `read_backend()`。

顺带钉住"零语义夹带"：改的只有首轴的取材处，元组的另外三轴（模型 / 维度 / 版本 id）
仍然逐字来自 `configured_embedding_scope()`，热集键的形状一格没变。
"""
import ast
from pathlib import Path

import pytest

from app.rag import hot_index, indexing
from tests.test_r231_no_half_switch import SHAPES, _configure

REPO_ROOT = Path(__file__).resolve().parents[1]
HOT_INDEX_SOURCE = REPO_ROOT / "app" / "rag" / "hot_index.py"

@pytest.mark.parametrize("env,constant,expected", SHAPES)
def test_the_hot_index_scope_key_moves_with_the_read_path(monkeypatch, env, constant, expected):
    """读取和热集使用同一引擎，对非法配置给出同一错误。"""
    _configure(monkeypatch, env, constant)
    if expected is None:
        with pytest.raises(ValueError, match="请配置 pgvector") as read:
            indexing.read_backend()
        with pytest.raises(ValueError, match="请配置 pgvector") as hot:
            hot_index.current_scope_key()
        assert str(read.value) == str(hot.value)
        return

    assert hot_index.current_scope_key()[0] == indexing.read_backend() == expected


@pytest.mark.parametrize("env,constant,expected", [shape for shape in SHAPES if shape[2] is not None])
def test_only_the_first_axis_moved(monkeypatch, env, constant, expected):
    """零语义夹带：另外三轴仍是 R22 口径源的原样，元组长度也没变。"""
    _configure(monkeypatch, env, constant)
    scope_key = hot_index.current_scope_key()
    scope = indexing.configured_embedding_scope()

    assert len(scope_key) == 4
    assert scope_key[1:] == (scope.embedding_model, scope.dimension, "")


def test_the_version_id_axis_is_untouched(monkeypatch):
    """带 index_version_id 进来时仍旧落在第四轴上，首轴改源不该碰它。"""
    monkeypatch.delenv(indexing.INDEX_BACKEND_ENV, raising=False)
    monkeypatch.setattr(indexing, "INDEX_BACKEND", indexing.INDEX_BACKEND_DEFAULT)

    assert hot_index.current_scope_key(index_version_id="v9")[3] == "v9"


# ------------------------------------------------------------------------ AST 棘轮

class _BackendReader(ast.NodeVisitor):
    """记下 `app/rag/hot_index.py` 里对裸 `INDEX_BACKEND` 的读，与 `read_backend()` 的调用。"""

    def __init__(self):
        self.stack = []
        self.raw_reads = []
        self.resolver_calls = {}

    def _enter(self, node):
        self.stack.append(node.name)
        self.generic_visit(node)
        self.stack.pop()

    visit_FunctionDef = _enter
    visit_AsyncFunctionDef = _enter
    visit_ClassDef = _enter

    def visit_Name(self, node):
        if node.id == "INDEX_BACKEND" and isinstance(node.ctx, ast.Load):
            self.raw_reads.append(tuple(self.stack))

    def visit_ImportFrom(self, node):
        for alias in node.names:
            if alias.name == "INDEX_BACKEND":
                self.raw_reads.append((node.lineno, "import"))
        self.generic_visit(node)

    def visit_Call(self, node):
        called = getattr(node.func, "id", None) or getattr(node.func, "attr", None)
        if called == "read_backend":
            self.resolver_calls.setdefault(tuple(self.stack), 0)
            self.resolver_calls[tuple(self.stack)] += 1
        self.generic_visit(node)


def _scan():
    visitor = _BackendReader()
    visitor.visit(ast.parse(HOT_INDEX_SOURCE.read_text(encoding="utf-8")))
    return visitor


def test_hot_index_no_longer_reads_the_bare_constant():
    """这枚文件里不许再有任何一处读 `INDEX_BACKEND` 本体（含 import 位）。

    R231 的棘轮只管 `app/rag/indexing.py`，那一枚的作用域不会覆盖这里 —— 所以反引之后
    要在这一侧另起一枚，否则"首轴改回常量"没有任何东西会红。
    """
    assert _scan().raw_reads == [], _scan().raw_reads


def test_current_scope_key_actually_asks_the_resolver():
    """正向半枚：首轴必须**真的在调用** `read_backend()`，不是被改成字面量蒙过上一条。"""
    holders = {name[-1] for name, count in _scan().resolver_calls.items() if count}

    assert "current_scope_key" in holders, sorted(holders)
