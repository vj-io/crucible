# Task taxonomy and variation plan

"Meaningful Variation" is 20% of the score. The guide says tasks "must
differ in behaviour, rules, or interactions; simple rewording or renaming
does not constitute variation." The speaker's example: two sale banners
that differ in text and colour are not meaningful variation.

Crucible does not hope for variety. It plans it, then measures it.

## The design space

Every candidate occupies one slot: a value on each of three axes.

**Axis 1: subsystem** (from the adapter's code map; these are click's)

| Subsystem | Where | Example of what a feature here touches |
| --- | --- | --- |
| Parameter types | `types.py` | conversion, validation, metavars |
| Option and argument parsing | `core.py`, `parser.py` | how values are collected and checked |
| Command routing | `core.py` (`Group`) | how a command name resolves |
| Help and formatting | `formatting.py`, `core.py` | what `--help` prints |
| Terminal I/O | `termui.py`, `utils.py` | prompts, echo, styling |
| Context and value sources | `core.py` (`Context`) | defaults, env vars, lifecycle |
| Shell completion | `shell_completion.py` | completion items |
| Testing utilities | `testing.py` | `CliRunner`, `Result` |

**Axis 2: change kind**

| Kind | Meaning | Regression list |
| --- | --- | --- |
| New public API | A new class, function or decorator | All baseline tests stay |
| Extension | A new parameter or mode on something that exists; off by default | All baseline tests stay |
| Behaviour change | An existing default changes | Tests that assert the old behaviour are named in `expected_changes`, leave `pass_to_pass.json`, and are replaced by updated hidden tests |

The guide allows "changes to existing behaviour". A behaviour change is
still not a bug fix: the old behaviour was intended, and the task asks for a
different one.

**Axis 3: interaction depth**

| Depth | Meaning |
| --- | --- |
| Isolated | The feature stands alone |
| Paired | It must cooperate with one existing feature (for example defaults, or `envvar`) |
| Cross-cutting | It shows up in parsing, help output and error messages together |

## Planner constraints for a set of five

1. No two tasks share a subsystem.
2. All three change kinds appear.
3. At least two tasks are paired or cross-cutting.
4. No two tasks change the same top-level symbol.
5. Requirement counts differ: at least one small task (4 to 6 requirements)
   and one large (10 or more).

The planner proposes about eight slots, the setter fills them, and the
gates decide which five ship. If a constraint cannot be met after
rejections, plan more candidates. Do not relax the constraint.

## Seed ideas for click

A probe of the baseline source found none of these names or flags. That is a
text search, not proof: the novelty gate must confirm each one, and the
planner should treat this table as a starting point.

| Slot | Idea | Probe at baseline |
| --- | --- | --- |
| Parameter types / new API / isolated | `click.ByteSize` (the worked example) | no `ByteSize` |
| Parameter types / new API / paired | `click.Duration`: `"1h30m"` to `timedelta`, with bounds | no `timedelta` or `Duration` |
| Option parsing / extension / cross-cutting | Mutually exclusive options: a `conflicts_with=` parameter, a usage error naming both, and a note in help | no `mutually_exclusive`, `conflicts_with` |
| Option parsing / extension / paired | `unique=True` for `multiple=True` options: reject repeated values | no `unique=` |
| Option parsing / extension / paired | `requires=`: an option that needs another to be given | no `requires=` |
| Help and formatting / extension / cross-cutting | Help sections: `help_group="Output"` puts options under their own heading | no `help_group`, `OptionGroup` |
| Terminal I/O / new API / isolated | `click.echo_table(rows, headers)`: width-aware table output | no `format_table`, `def table` |
| Parameter types / new API / paired | `click.KeyValue`: `key=value` items, collected into a dict with `multiple=True` | no `KeyValue` |
| Help and formatting / behaviour change / paired | A changed default in how help shows something that exists today (the setter proposes which; the judge confirms the old behaviour was intended) | n/a |

Avoid: command-name suggestions ("Did you mean") and deprecation markers,
which exist at the baseline. Anything about command aliases needs a careful
novelty check: the word appears in the source.

## Writing a task

**Requirements.** Numbered R1 to Rn. Each one is a single testable
statement of behaviour. State exact messages where the tests check them.
State what is not accepted as well as what is.

**Instruction.** Follows `prompts/instruction_style.md`: the problem in two
sentences, a short usage example, the numbered requirements, then
constraints. It names the public API and never names a file to edit beyond
the package root.

**Tests.** One per requirement facet, named `test_r<N>_...`, each checking
its own requirement. See `HARBOR_TASK_SPEC.md`.

**Size.** A reference patch of roughly 40 to 250 added lines. Smaller is
usually a tweak; larger is hard to validate in the time available.

## Difficulty

Difficulty is measured, not assigned. Until calibration runs, `task.toml`
says `difficulty = "unknown"`. Things that tend to make a task harder, which
the planner can use to spread the set:

- more requirements, and requirements that interact;
- a constraint that only the existing suite reveals (the worked example
  has one: click's `test_light_imports` forbids importing `fractions` or
  `decimal`, so exact arithmetic must be done with integers);
- behaviour spread over parsing, help and errors;
- exact output formats.
