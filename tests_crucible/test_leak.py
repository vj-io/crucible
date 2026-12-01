from crucible.gates import leak


def test_example_passes(example_ws):
    ws, cand = example_ws
    g = leak.run(cand, ws, 30)
    assert g.passed, open(g.details_path).read()


def test_quoted_patch_line_fails(example_ws):
    ws, cand = example_ws
    ws.instruction.write_text(
        ws.instruction.read_text()
        + '\nUse `return f"ByteSize(min={self.min!r}, max={self.max!r})"`\n'
    )
    g = leak.run(cand, ws, 30)
    assert not g.passed and g.metrics["shared_lines"] == 1


def test_short_shared_line_is_fine(example_ws):
    ws, cand = example_ws
    ws.instruction.write_text(ws.instruction.read_text() + '\n`name = "bytesize"`\n')
    assert leak.run(cand, ws, 30).passed


def test_source_path_named_fails(example_ws):
    ws, cand = example_ws
    ws.instruction.write_text(
        ws.instruction.read_text() + "\nEdit `src/click/types.py`.\n"
    )
    g = leak.run(cand, ws, 30)
    assert not g.passed and g.metrics["source_paths_named"] >= 1


def test_file_name_only_fails_but_package_root_is_fine(example_ws):
    ws, cand = example_ws
    assert "/app/src/click" in ws.instruction.read_text()
    ws.instruction.write_text(ws.instruction.read_text() + "\nPut it in types.py.\n")
    assert not leak.run(cand, ws, 30).passed


def test_private_name_fails(example_ws):
    ws, cand = example_ws
    ws.instruction.write_text(
        ws.instruction.read_text() + "\nKeep the table in `_units`.\n"
    )
    g = leak.run(cand, ws, 30)
    assert not g.passed and g.metrics["private_names"] == 1
