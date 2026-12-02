import click


def test_r5_source_limit():
    assert getattr(click, "source_limit_7fded9", None) is not None

