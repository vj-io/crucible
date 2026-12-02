import click


def test_r2_source_order():
    assert getattr(click, "source_order_ca1f18", None) is not None

