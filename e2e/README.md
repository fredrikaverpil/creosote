# End-to-end tests

Creosote runs on popular open-source projects, set up the way their maintainers
would set it up in CI:

1. Clone the project at a pinned commit.
2. Create a `.venv` inside the clone with the Python version the project
   requires, and install the project into it as intended (`uv pip install -e
   .`, or the project's own requirements file), so only its runtime
   dependencies are installed.
3. Run Creosote in the project root on the project's main dependency section
   (`project.dependencies`, `tool.poetry.dependencies`, Pipfile `packages` or
   `requirements.txt`), configured as a maintainer would: paths and
   exclusions.
4. Triage the outcome: every reported unused dependency gets a verdict with
   evidence, and every dependency reported as used is checked against the import
   it matched.
5. Assert the verified outcome on Linux, macOS and Windows: locally on the
   current OS, and on all three in a CI workflow that is run by hand.

A verdict is one of:

- **Unused**: the dependency is truly unused.
- **Invisible use**: the dependency is used in a way Creosote cannot see (entry
  points, `importlib`, runtime-only such as database drivers). Excluded with
  `--exclude-dep` in the manifest, with a comment saying why, as a maintainer
  would.
- **Bug**: Creosote is wrong. Fixed in Creosote, after which the expected
  outcome changes.

## Reruns and assertions

A rerun gives the same outcome: each project is pinned to a commit and a Python
minor version, and dependencies install with `--exclude-newer` set to the
manifest's date. Creosote runs with the newest Python it supports (the
manifest's `creosote-python`), as `uvx` and `uv tool install` pick it, and with
its own dependencies from `uv.lock`: it parses code with its own interpreter's
grammar, so its Python must be at least as new as the project's. Its arguments
are given per project on the command line; the clone is never modified.

Each run asserts two things:

1. **Outcome**: Creosote's JSON output, exit code included, equals the
   committed expected file for the project and OS (`git diff`).
2. **Cross-check**: an independent scan (`e2e/probe.py`, run with the venv's
   Python) agrees with Creosote on which installed dependencies are used. It
   locates each import as Python's path finder would, without running any
   code, and credits the distributions whose RECORD lists the located file:
   `import google.auth` credits google-auth, not protobuf. Dependencies that
   are not installed are not cross-checked, since both could only guess their
   import names.

The rows below were verified by hand against the outcome when the project was
picked. A pin bump changes the expected files, and then the rows are verified
again.

## Running

Projects are listed in `e2e/projects.toml`. The runner needs `uv` and `git`:

```sh
uv run e2e/run.py [project...]
git diff --stat e2e/expected
```

Without project names, all projects run. Clones and venvs go to `e2e/work/`
(gitignored); a clone is fetched only when missing or at another commit, and its
`.venv` is recreated on every run. The runner writes each project's output to
`e2e/expected/<project>.<os>.json` for the current OS (`linux`, `macos` or
`windows`) and exits 1 if the cross-check fails. Git shows how the outcome
changed: commit the files once verified, or `git checkout e2e/expected`.

The `e2e` workflow runs the runner on Linux, macOS and Windows when started by
hand (`gh workflow run e2e`). It fails when the cross-check fails or an expected
file changes (`git diff --stat` in the log), and then uploads that OS's expected
files as the artifact `e2e-<os>`. To review and commit them:

```sh
gh run download <run-id> -n e2e-<os> -D e2e/expected
git diff e2e/expected
```

## What the projects must exhibit

Projects are picked deliberately: each feature and edge case below is shown by
at least one project, in the outcome or the scanned code. A new feature or edge
case adds a row and a project that shows it, or goes to the list of rows not
shown by any project. Rows are also tested in `tests/` wherever a small fixture
can show them.

### Dependency specification

| Edge case                                                                  | Project                                                                            |
| -------------------------------------------------------------------------- | ---------------------------------------------------------------------------------- |
| PEP 621 `project.dependencies`                                             | amaranth, black, docker-py, flask, httpx, jax-md, mypy, pandas-stubs, python-genai |
| Poetry `tool.poetry.dependencies`                                          | rembg, textual                                                                     |
| Poetry dependency with `markers` or `python` keys                          | rembg (`markers`), textual (`python`)                                              |
| Poetry `python` entry (always left out)                                    | rembg, textual                                                                     |
| Pipfile `packages`                                                         | checkov, taipy                                                                     |
| Pipfile dependency with markers                                            | checkov, taipy                                                                     |
| `requirements.txt`                                                         | healthchecks                                                                       |
| Same dependency declared twice with different markers                      | mypy (`typing_extensions`)                                                         |
| Dependency names that differ only in case, `-`, `_` or `.` from the import | healthchecks (`Django`, `PyJWT`), mypy (`typing_extensions`)                       |
| Dependency with extras (`requests[socks]`)                                 | healthchecks (`Django[argon2]`), python-genai (`google-auth[requests]`)            |

### Imports

| Edge case                                                                 | Project                                                                                      |
| ------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------- |
| Import inside a function (deferred)                                       | mypy                                                                                         |
| Optional import in `try`/`except ImportError`                             | python-genai, rembg                                                                          |
| Import under `if TYPE_CHECKING`                                           | httpx, textual                                                                               |
| Relative imports (ignored)                                                | httpx, textual                                                                               |
| Imports only in `.pyi` stubs                                              | mypy, pandas-stubs                                                                           |
| Django `INSTALLED_APPS` and `MIDDLEWARE` (`--django-settings`)            | healthchecks                                                                                 |
| Dependency only loaded via `importlib` or as a backend (invisible)        | checkov (aiodns), httpx (anyio), jax-md (jaxlib), taipy (gevent-websocket, simple-websocket) |
| Runtime-only dependency, never imported (e.g. a database driver)          | healthchecks (psycopg), rembg (python-multipart)                                             |
| Dev tool declared as a runtime dependency, never imported (e.g. a linter) | rembg (black, flake8, mypy)                                                                  |
| Platform-specific import (Windows only)                                   | docker-py (pywin32)                                                                          |

### Resolving imports to dependencies

| Edge case                                                                    | Project                                                                                       |
| ---------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------- |
| Import name differs from the distribution name (`yaml`, `PIL`, `jwt`)        | amaranth, checkov, healthchecks, rembg, taipy                                                 |
| Namespace packages (e.g. `google.auth`)                                      | jax-md (pymatgen), python-genai (google-auth)                                                 |
| Distribution that is a single top-level module (e.g. `typing_extensions.py`) | black, checkov, mypy, taipy                                                                   |
| Distribution without `top_level.txt`                                         | every project                                                                                 |
| Distribution with several top-level packages (e.g. pyyaml: `_yaml`, `yaml`)  | checkov, healthchecks, taipy                                                                  |
| Dependency declared without a marker but not installed (import name guessed) | rembg                                                                                         |
| Dependency declared with a marker that is not installed on the current OS    | checkov, docker-py, mypy, rembg, taipy, textual                                               |
| Modules on `sys.path` via a `.pth` file (Windows only)                       | docker-py (pywin32's `win32api`)                                                              |
| Different outcome per OS                                                     | docker-py (pywin32 checked on Windows only), taipy (watchdog's `_watchdog_fsevents` on macOS) |

### Configuration and features

| Edge case                                                | Project                                                                                                   |
| -------------------------------------------------------- | --------------------------------------------------------------------------------------------------------- |
| Flat layout (source not in `src/`)                       | amaranth, checkov, docker-py, healthchecks, httpx, jax-md, mypy, pandas-stubs, python-genai, rembg, taipy |
| `src/` layout (default `--path`)                         | black, flask, textual                                                                                     |
| Windows venv layout (`Lib\site-packages`, `\` in RECORD) | every project, on Windows                                                                                 |
| `--exclude-dep` for invisible uses                       | checkov, healthchecks, httpx, jax-md, rembg, taipy                                                        |
| Excluded dependency that is not installed                | rembg (python-multipart)                                                                                  |
| Project with no unused dependencies (exit code 0)        | amaranth, black, docker-py, flask, healthchecks, httpx, mypy, pandas-stubs, taipy                         |
| Project with unused dependencies (exit code 1)           | checkov, jax-md, python-genai, rembg, textual                                                             |

### Not shown by any project

Left to tests in `tests/`, where a small fixture can show them:

- PEP 621 `project.optional-dependencies`, PEP 735 `dependency-groups` and
  their `{include-group = "..."}` entries, Poetry groups and legacy
  `tool.poetry.dev-dependencies`, PDM `tool.pdm.dev-dependencies`, uv's legacy
  `tool.uv.dev-dependencies`, Pipfile `dev-packages`.
- pip-tools `requirements.in`; requirements files with `-r`/`-c` includes,
  `-e`, hashes or markers.
- Direct URL, VCS or local path dependencies; a self-referencing extra
  (`mypkg[extra]` in its own optional dependencies).
- `from <namespace> import <package>` (e.g. `from google.cloud import
  storage`).
- Imports in Jupyter notebooks (`.ipynb`).
- Source files with a syntax error.
- Type stub packages (`types-*`, `*-stubs`) as dependencies.
- A local module with the same name as a dependency's import.
- Dev dependencies used only in `tests/` (several `--path` values).
- Several `--venv` values; `--venv` pointing at site-packages or at `.`.
- `--use-feature fail-excluded-and-not-installed` and `fail-redundant-excludes`.
- An editable install of a dependency.
- A dependency vendoring `*.dist-info` folders (e.g. `setuptools/_vendor`), or
  a vendored one for a name that is also installed top-level.
- A version with local, epoch or post segments (`2.1.0+cpu`) in a declared
  dependency's folder name.
- A top-level extension module (`.so`/`.pyd`).
- Two dependencies providing the same import name (e.g. opencv variants).
- Two `*.dist-info` folders for one dependency, and legacy `*.egg-info`
  installs: tested by hand when needed.
