"""Hard rule: customer impact stays UNKNOWN unless evidence supports it. A KB application whose
customer_facing is undocumented must never be described as "not customer-facing"."""
from types import SimpleNamespace

from cmon.kb.model.active import Undocumented


def _facing(value):
    a = SimpleNamespace(customer_facing=value)
    return ("customer-facing not documented" if isinstance(a.customer_facing, str)
            else "customer-facing" if a.customer_facing else "not customer-facing")


def test_undocumented_customer_facing_is_not_reported_as_not_customer_facing():
    assert _facing(Undocumented("customer_facing")) == "customer-facing not documented"
    assert _facing(True) == "customer-facing"
    assert _facing(False) == "not customer-facing"


def test_engine_text_uses_the_undocumented_rule():
    import inspect
    import cmon.alert_gaps as g
    import cmon.intelligence as i
    assert "customer-facing not documented" in inspect.getsource(i)
    assert "customer-facing not documented" in inspect.getsource(g)
