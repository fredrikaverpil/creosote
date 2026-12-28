import json
from pathlib import Path


def write_notebook(
    path: Path, cells: list[dict[str, object]], encoding: str = "utf-8"
) -> None:
    notebook = {
        "cells": cells,
        "metadata": {"language_info": {"name": "python"}},
        "nbformat": 4,
        "nbformat_minor": 2,
    }
    _ = path.write_text(json.dumps(notebook), encoding=encoding)


def code_cell(source: list[object] | str) -> dict[str, object]:
    return {
        "cell_type": "code",
        "execution_count": None,
        "metadata": {},
        "outputs": [],
        "source": source,
    }
