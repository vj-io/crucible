import click


def test_r6_values_names():
    assert getattr(click, "values_names_b39429", None) is not None

