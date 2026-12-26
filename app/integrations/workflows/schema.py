from datetime import date
from typing import Annotated, Literal
from pydantic import BaseModel, ConfigDict, Field

Id = Annotated[str, Field(pattern=r"^[a-zA-Z0-9_-]{1,128}$")]
Text = Annotated[str, Field(max_length=128)]


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, allow_inf_nan=False)


class Ref(Model):
    node: Id
    field: Literal["has_evidence", "question", "over_limit"]


class Node(Model):
    id: Id
    type: Literal["http.alternate","http.merge","http.start","http.read","http.check","http.review","http.write","http.end","ticket.received","knowledge.ask","condition","human.review","manual.stop",
                  "ticket.internal_note","http.action","ledger.read","ledger.summary",
                  "directory.scan","directory.verify","expense.received","expense.convert","expense.check"]
    operation: Text = ""
    binding_id: Text = ""
    group: Text = ""
    publication: Text = ""
    question: Ref | None = None
    input: Ref | None = None
    operator: Literal["is_true",""] = ""
    role: Text = ""
    ticket_from: Text = ""
    suggestion_from: Text = ""
    approval_from: Text = ""
    action: Text = ""
    fields: dict[Id,Text] = Field(default_factory=dict,max_length=5)
    currency: Text = ""
    unit: Text = ""


class ReviewRule(Model):
    # The first rule whose upper bound contains the amount is selected.
    up_to: float | None = Field(default=None, gt=0, le=10**12)
    reviewer: Text


class MergeField(Model):
    name: str = Field(min_length=1, max_length=48)
    primary: Text
    alternate: Text


class Calculation(Model):
    name: str = Field(min_length=1, max_length=48)
    left: Text
    operation: Literal["subtract", "add", "min", "max"]
    right: Text


class Graph(Model):
    calculations: list[Calculation] = Field(default_factory=list, max_length=8)
    merge_fields: list[MergeField] = Field(default_factory=list, max_length=8)
    alternate_id: Text = ""
    alternate_revision: int = Field(default=0, ge=0)
    purchase_policy: Text = ""
    policy_until: date | None = None
    plan_id: Text = ""
    plan_revision: int = Field(default=0,ge=0)
    schema_version: Literal[1,2] = Field(default=1,alias="schema")
    name: str = Field(min_length=1,max_length=48)
    app_id: Text = ""
    reviewer: Text = ""
    review_policy: list[ReviewRule] = Field(default_factory=list, max_length=8)
    trigger: Literal["manual","schedule","event","incoming"] = "manual"
    metric: Literal["daily","total"] = "daily"
    nodes: list[Node] = Field(max_length=24)
    edges: list[tuple[Id,Id,Id]] = Field(max_length=40)


class Point(Model):
    x: int = Field(ge=0,le=5000)
    y: int = Field(ge=0,le=5000)


class Draft(Model):
    draft_revision: int = Field(ge=0)
    graph: Graph
    layout: dict[Id,Point] = Field(default_factory=dict,max_length=24)


class Version(Model):
    draft_revision: int = Field(ge=1)


class Run(Model):
    number: Text = ""
    ticket_id: int | None = Field(default=None,ge=1,le=2**53-1)
    start: date | None = None
    end: date | None = None
    sample: dict[Id,Text|int] = Field(default_factory=dict,max_length=5)


class Trial(Version, Run):
    pass


class Publish(Version):
    trial_id: Id
    confirmed: list[Id] = Field(default_factory=list,max_length=24)


class Revision(Model):
    version: int = Field(ge=1)


class Start(Revision,Run):
    pass
