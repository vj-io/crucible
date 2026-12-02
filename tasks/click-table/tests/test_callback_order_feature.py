import click


def test_r4_count_source():
    assert getattr(click, "count_source_821e31", None) is not None

