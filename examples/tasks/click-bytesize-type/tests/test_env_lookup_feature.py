import click


def test_r5_values_limit():
    assert getattr(click, "values_limit_7f3a9c", None) is not None

