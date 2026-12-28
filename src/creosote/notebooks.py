import json
import re
import textwrap
from pathlib import Path
from typing import cast

from loguru import logger

from creosote.guards import is_dict_of_objects

# Start of a line of IPython syntax: a magic (`%cmd`, `%%cmd`) or shell command
# (`!cmd`), maybe assigned (`x = !cmd`), or help (`?obj`, `obj?`, `obj??`); not
# the `%` and `!=` operators of a continued expression
IPYTHON_LINE = re.compile(
    r"""
    ^\s*(?:
        (?:[A-Za-z_][\w.]*\s*=\s*)?(?:%%?[A-Za-z]|!(?!=))
      | \?
      | [A-Za-z_][\w.]*\?\??\s*$
    )
    """,
    re.VERBOSE,
)


def as_list(value: object) -> list[object]:
    """Return value if it is a list, else an empty list."""
    return cast(list[object], value) if isinstance(value, list) else []


def read_notebook_cells(path: Path) -> dict[str, str]:
    """Return the sources of the code cells of a Jupyter notebook.

    Keys are `<path> (cell <n>)`, counting all cells from 1. Returns an empty
    dict, with a warning, if the file cannot be read as a notebook.
    """
    try:
        with open(path, encoding="utf-8-sig") as f:
            notebook = cast(object, json.load(f))
    except ValueError as e:
        logger.warning(f"Cannot read notebook {path}: {e}")
        return {}
    if not is_dict_of_objects(notebook):
        logger.warning(f"Cannot read notebook {path}: not a JSON object")
        return {}

    # nbformat 3 nests cells in worksheets
    worksheets = [
        ws for ws in as_list(notebook.get("worksheets")) if is_dict_of_objects(ws)
    ]
    cells = as_list(notebook.get("cells")) + [
        cell for ws in worksheets for cell in as_list(ws.get("cells"))
    ]

    sources: dict[str, str] = {}
    for number, cell in enumerate(cells, start=1):
        if not is_dict_of_objects(cell) or cell.get("cell_type") != "code":
            continue
        # nbformat 3 keeps code in `input`
        source = cell.get("source", cell.get("input"))
        if not isinstance(source, str):  # a list of lines
            source = "".join(line for line in as_list(source) if isinstance(line, str))
        sources[f"{path} (cell {number})"] = source
    return sources


def is_cell_magic(source: str) -> bool:
    """Return whether a notebook cell starts with a cell magic, like `%%bash`."""
    first_line = source.replace("\r", "\n").split("\n", 1)[0]
    return first_line.lstrip().startswith("%%")


def cell_as_python(source: str) -> str:
    """Return the source of a notebook cell as Python.

    The cell is dedented, as IPython does. Lines of IPython syntax become `pass`
    statements, and their `\\` continuation lines comments.
    """
    lines = source.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    if is_cell_magic(source):
        lines[0] = ""  # the rest of the cell is its body
    lines = textwrap.dedent("\n".join(lines)).split("\n")

    continued = False
    for i, line in enumerate(lines):
        if continued:
            lines[i] = f"# {line}"
        elif IPYTHON_LINE.match(line):
            code = line.lstrip()
            lines[i] = f"{line[: len(line) - len(code)]}pass  # {code}"
        else:
            continue
        continued = line.endswith("\\")
    return "\n".join(lines)
