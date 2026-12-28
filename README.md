# creosote

Identify unused dependencies and avoid a bloated virtual environment.

> [!IMPORTANT]
>
> Creosote 6.0 has breaking changes. See the
> [migration guides](https://github.com/fredrikaverpil/creosote#-migration-guides).

## ⚡️ Quickstart

Install creosote in separate virtual environment, using e.g.
[`uv tool`](https://docs.astral.sh/uv/concepts/tools/):

```bash
uv tool install creosote
```

Scan virtual environment for unused dependencies
([PEP-621](https://peps.python.org/pep-0621/) example below, but
[Poetry](https://python-poetry.org/), [Pipenv](https://github.com/pypa/pipenv),
[PDM](https://pdm.fming.dev/latest/) and `requirements.txt` files are also
supported,
[see this table](#which-dependency-specification-toolingstandards-are-supported)):

```
$ creosote
Found dependencies in pyproject.toml: loguru, pip-requirements-parser, requests, toml
Oh no, bloated venv! 🤢 🪣
Unused dependencies found: requests
```

And after having removed/uninstalled `requests`:

```
$ creosote
Found dependencies in pyproject.toml: loguru, pip-requirements-parser, toml
No unused dependencies found! ✨
```

✋ Note that you will likely not be able to run `creosote` as-is, but will have
to configure it so it understands your project structure.

Get help:

```bash
creosote --help
```

## ⚙️ Configuration

You can configure creosote using commandline arguments or in your
`pyproject.toml`.

### Using commandline arguments

#### Required arguments

| Argument      | Default value                                    | Description                                                                                            |
| ------------- | ------------------------------------------------ | ------------------------------------------------------------------------------------------------------ |
| `--venv`      | Path to activated virtual environment or `.venv` | The path(s) to your virtual environment or site-packages folder.                                       |
| `--path`      | `src`                                            | The path(s) to your source code, one or more files/folders (`.py`, `.pyi` and `.ipynb` files).         |
| `--deps-file` | `pyproject.toml`                                 | The path to the file specifying your dependencies, like `pyproject.toml`, `requirements_*.txt \| .in`. |
| `--section`   | `project.dependencies`                           | The toml section(s) to parse, e.g. `project.dependencies`.                                             |

#### Optional arguments

| Argument                      | Default value | Description                                                                                  |
| ----------------------------- | ------------- | -------------------------------------------------------------------------------------------- |
| `--exclude-dep`               |               | Dependencies you wish to not scan for.                                                       |
| `--suppress-exclude-warnings` | `false`       | Log redundant or not installed exclusions at debug level unless they cause the scan to fail. |
| `--django-settings`           |               | The path to your Django settings file.                                                       |
| `--use-feature`               |               | Enable an optional feature, see Features below.                                              |
| `--format`                    | `default`     | The output format, valid values are `default`, `no-color`, `porcelain` or `json` (unstable). |
| `--verbose`                   | `false`       | Log debug messages. No effect with `porcelain` or `json`.                                    |

### Using `pyproject.toml`

```toml
[tool.creosote]
venvs=[".venv"]
paths=["src"]
deps-file="pyproject.toml"
sections=["project.dependencies"]
exclude-deps =[
  "pyodbc",
  "pg8000",
]
# Log redundant or not installed exclusions at debug level unless they cause the scan to fail
suppress-exclude-warnings = true
# Django settings file path (relative to pyproject.toml)
django-settings = "myproject/settings.py"
```

Command-line arguments take precedence: a list argument such as `--path` or
`--exclude-dep` replaces the list set here, it does not add to it.

## 🤔 How this works

The creosote tool will first scan the given python file(s) for all its imports.
Then it fetches all dependency names (from the dependencies spec file). If a
dependency has an
[environment marker](https://packaging.python.org/en/latest/specifications/dependency-specifiers/#environment-markers)
and isn't installed in the venv, creosote skips it. Finally, all imports are
associated with their corresponding dependency name (requires the virtual
environment for resolving and the ability to read the dependency's `RECORD` or
`top_level.txt` file). If a dependency does not have any imports associated, it
is considered unused.

Because Python loads local project modules and the standard library before
installed packages, Creosote avoids crediting imports of those names to a
dependency (for example, when a wheel ships a stray `tests/` or `test/`
package).

Creosote also scans the Django settings `INSTALLED_APPS` and `MIDDLEWARE` lists
when the option `--django-settings` argument is used.

See the `main` function in
[`cli.py`](https://github.com/fredrikaverpil/creosote/blob/main/src/creosote/cli.py)
for a terse overview of the logic.

### 🌶️ Features

These optional features enable new/experimental functionality, that may be
backward incompatible and may be removed/changed at any time. Some features may
become mandatory for a target release version e.g. the next major release.
Enable using `--use-feature <FEATURE>`. Use at your own risk!

| Feature                           | Description                                                                                                                                                                                                                                                                                             | Target version |
| --------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | -------------- |
| `fail-excluded-and-not-installed` | When a dependency excluded from the scan (using `--exclude-dep`) is not installed in a given virtual environment, return with exit code 1.                                                                                                                                                              | N/A            |
| `fail-redundant-excludes`         | When excluding a dependency from the scan (using `--exclude-dep`) and if the exclusion is redundant — either because an import was detected (the dep would have been found as used anyway) or because the dep is a transitive dependency (not in the dependency spec at all) — return with exit code 1. | experimental   |

### 😤 Known limitations

- `importlib` imports are not detected by the AST parser (a great first
  contribution for anyone inclined 😄, reach out!).

## 🥧 History and ambition

This project was inspired by security vulnerability reports about production
dependencies that were shipped into production but turned out to be unused.
Creosote aims to help prevent such occurrences and reduce noise from bots like
[Dependabot](https://github.com/dependabot) or
[Renovate](https://github.com/renovatebot/renovate) for simply unused
dependencies.

The intent is to run Creosote in CI (or with
[pre-commit](https://pre-commit.com)) to detect cases where developers forget to
remove unused dependencies, especially during refactorings. Creosote can
identify both unused production dependencies and developer dependencies,
depending on your objectives.

## 🤨 FAQ

### Which dependency specification tooling/standards are supported?

| Tool/standard                                                                                                               | Supported | `--deps-file` value           | Example `--section` values                                                                                                                                                  |
| --------------------------------------------------------------------------------------------------------------------------- | :-------: | ----------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| [PDM](https://pdm.fming.dev/latest/) and [PEP-582](https://peps.python.org/pep-0582/)                                       |    ✅     | `pyproject.toml`              | `project.dependencies`,<br>`project.optional-dependencies.<GROUP>`,<br>`tool.pdm.dev-dependencies`                                                                          |
| [Pipenv](https://pipenv.pypa.io/en/latest/)                                                                                 |    ✅     | `Pipfile`<br>`pyproject.toml` | `packages`, `dev-packages`<br>`project.dependencies`, `project.optional-dependencies.<GROUP>`, `dependency-groups`                                                          |
| [Poetry](https://python-poetry.org/)                                                                                        |    ✅     | `pyproject.toml`              | `tool.poetry.dependencies`,<br>`tool.poetry.dev-dependencies` (legacy),<br>`tool.poetry.group`,<br>`tool.poetry.group.<GROUP>`,<br>`tool.poetry.group.<GROUP>.dependencies` |
| [uv](https://docs.astral.sh/uv/)                                                                                            |    ✅     | `pyproject.toml`              | `project.dependencies`,<br>`project.optional-dependencies.<GROUP>`,<br>`dependency-groups`,<br>`tool.uv.dev-dependencies` (legacy)                                          |
| Legacy Setuptools (`setup.py`)                                                                                              |    ❌     |                               |                                                                                                                                                                             |
| [PEP-508](https://peps.python.org/pep-0508/) (`requirements.txt`, [pip-tools](https://pip-tools.readthedocs.io/en/latest/)) |    ✅     | `*.[txt\|in]`                 | N/A                                                                                                                                                                         |
| [PEP-621](https://peps.python.org/pep-0621/)                                                                                |    ✅     | `pyproject.toml`              | `project.dependencies`,<br>`project.optional-dependencies.<GROUP>`                                                                                                          |
| [PEP-735](https://peps.python.org/pep-0735/)                                                                                |    ✅     | `pyproject.toml`              | `dependency-groups`                                                                                                                                                         |

Only the sections in the table and those described here are accepted.
`project.optional-dependencies` and `tool.pdm.dev-dependencies` read every
group; add `.<GROUP>` to read one.

`tool.uv.dev-dependencies` is uv's
[legacy list](https://docs.astral.sh/uv/concepts/projects/dependencies/#legacy-dev-dependencies)
of developer dependencies, from before `[dependency-groups]`. uv still supports
it, and combines it with the `dev` group. Creosote reads each section on its
own: if you use both, add `dependency-groups.dev` too.

A group section is read with the groups it includes: `dependency-groups` reads
every group, `dependency-groups.<GROUP>` one group and the groups it includes.
Poetry groups work the same: `tool.poetry.group.<GROUP>` reads the group's
`dependencies` and those of the groups in its `include-groups`;
`tool.poetry.group` reads every group. As in Poetry, a group is its table in
`[tool.poetry.group]`, in `[dependency-groups]` or in both, so in a project with
`[tool.poetry.group]` either section reads both tables of a group.
`tool.poetry.group.<GROUP>.dependencies` reads that table only.

#### Why are my Django dependencies reported as unused?

Django dependencies are often added to the `INSTALLED_APPS` and `MIDDLEWARE`
lists in `settings.py` file as strings, without being directly imported in your
source code. Because Creosote's default import scanner looks for explicit
`import` statements, it may incorrectly flag these dependencies as unused.

To resolve this, you can use the `--django-settings` command-line argument or
the `django-settings` key in your `pyproject.toml` to point Creosote to your
Django settings file. Creosote will then parse the `INSTALLED_APPS` and
`MIDDLEWARE` lists to correctly identify those dependencies as used.

#### 📔 Notes on [PEP-508](https://peps.python.org/pep-0508) (`requirements.txt`)

When using `requirements.txt` files to specify dependencies, there is no way to
tell which part of `requirements.txt` specifies production vs developer
dependencies. Therefore, you have to break your `requirements.txt` file into
e.g. `requirements-prod.txt` and `requirements-dev.txt` and use any of them as
input. When using [pip-tools](https://pip-tools.readthedocs.io/en/latest/), you
likely want to point Creosote to scan your `*.in` file(s).

#### 📓 Notes on [PEP-582](https://peps.python.org/pep-0582/) (`__pypackages__`)

Creosote supports the `__pypackages__` folder, although PEP-582 was rejected.
There is no reason to remove support for this today, but in case supporting this
becomes cumbersome in the future, supporting PEP-582 might be dropped.

```bash
creosote --venv __pypackages__
```

### Can I specify multiple toml sections?

Yes, you can specify a list of sections after the `--section` argument. It all
depends on what your setup looks like and what you set out to achieve.

```bash
creosote --section project.dependencies --section project.optional-dependencies.lint --section project.optional-dependencies.test
```

### Can I exclude dependencies from the scan?

Yes, you can use the `--exclude-dep` argument to specify one or more
dependencies you do not wish to get warnings for.

This feature is intended for dependencies you must specify in your dependencies
spec file, but which you don't import in your source code. An example of such a
dependency are database drivers, which are commonly only defined in connection
strings and will signal to the ORM which driver to use.

```bash
creosote --exclude-dep pyodbc --exclude-dep pg8000
```

If several projects share an exclusion list, use `--suppress-exclude-warnings`
or set `suppress-exclude-warnings = true` in `[tool.creosote]` to suppress
warnings about entries that are redundant or not installed. You can still see
them with `--verbose`. With `--use-feature fail-redundant-excludes` or
`--use-feature fail-excluded-and-not-installed`, the matching entries are always
reported as warnings so you can see why the scan failed.

### Can I run Creosote on Jupyter notebook (\*.ipynb) files?

Yes, Creosote scans the code cells of any Jupyter notebook for imports. IPython
magics (`%time`, `%%time`) and shell commands (`!pip install ...`) are skipped.

### Can I use Creosote's output in a script?

Yes, use `--format porcelain`. It prints only the unused dependencies to
stdout, one per line. Warnings and errors go to stderr, such as a source file
that cannot be parsed, so keep the two streams apart. The exit code tells the
outcome:

| Exit code | Meaning                                                              |
| --------- | -------------------------------------------------------------------- |
| `0`       | No unused dependencies found.                                        |
| `1`       | Unused dependencies found, or a `--use-feature fail-*` check failed. |
| `2`       | Invalid configuration, with an error message on stderr.              |

The `default` and `no-color` formats are meant for humans: their messages go to
stderr and may change in any release.

`--format json` (unstable) prints the whole run as JSON on stdout: the
configuration, each dependency with the import names found for it and the
imports that matched, the sources that cannot be parsed, and the results. Its
shape follows Creosote's internal data structures and may change in any release.
Warnings go to stderr, as with `porcelain`. On exit code 2 it prints nothing on
stdout.

### Which Python should run Creosote?

Creosote finds your imports by parsing your source code with the `ast` module of
the Python it runs on, and that parser only knows the syntax of its own Python
version and earlier ones. Python almost never removes syntax, so a newer Python
parses code written for an older one, at most with a warning for deprecated
syntax.

If syntax cannot be parsed, Creosote logs a warning and skips the file, so
its imports are missed and dependencies imported only there are reported unused.
If a venv's Python is newer than Creosote's, it also suggests running Creosote
on that Python.

### Can I run Creosote in a GitHub Action workflow?

Yes, run it in a step after your virtual environment is set up, e.g.
`uvx creosote --venv .venv`. Creosote runs on itself in
[`.github/workflows/ci.yml`](https://github.com/fredrikaverpil/creosote/blob/main/.github/workflows/ci.yml)
(the `py:deps` task in
[`mise.toml`](https://github.com/fredrikaverpil/creosote/blob/main/mise.toml)).

### Can I run Creosote with [pre-commit](https://pre-commit.com)?

Yes, see example in
[`.pre-commit-config.yaml`](https://github.com/fredrikaverpil/creosote/blob/main/.pre-commit-config.yaml).

<details>
<summary>Here's another example setup, if already have Creosote installed onto $PATH (via e.g. `uv`).</summary>

```yaml
# .pre-commit-config.yaml

repos:
  - repo: local
    hooks:
      - id: system
        name: creosote
        entry:
          creosote --venv .venv --path src --deps-file pyproject.toml --section
          project.dependencies
        pass_filenames: false
        files: \.(py|toml|txt|in|lock)$
        language: system
```

</details>

### What's with the name "creosote"?

This tool has borrowed its name from the
[Monty Python scene about Mr. Creosote](https://www.youtube.com/watch?v=aczPDGC3f8U).

## 🌀 Migration guides

See the
[changelog](https://github.com/fredrikaverpil/creosote/blob/main/CHANGELOG.md)
for all changes.

<details>
<summary>creosote 5.x to 6.0</summary>

Release PR: [#459](https://github.com/fredrikaverpil/creosote/pull/459)

- Python 3.11 or later is required.
- `--include-deferred` and `include-deferred` in `[tool.creosote]` are removed:
  imports anywhere in a file are always scanned. Remove them.
- The 2.x arguments `--exclude-deps`, `--paths` and `--sections` fail as
  unrecognized arguments. Use `--exclude-dep`, `--path` and `--section`, once
  per value.
- `--exclude-dep` and `--use-feature` replace the `exclude-deps` and `features`
  lists in `[tool.creosote]` instead of adding to them. Repeat the configured
  values on the command line to keep them.
- Configuration errors exit with code 2 and an error message: a missing
  `--deps-file`, `--path`, `--venv` or `--django-settings` path, an unsupported
  deps file or section, unknown keys or invalid values in `[tool.creosote]`, a
  `[tool]` or `[tool.creosote]` that is not a table, and invalid TOML in
  `pyproject.toml`.
- `--section` accepts only the
  [supported sections](#which-dependency-specification-toolingstandards-are-supported),
  not any table below `project`, `tool.pdm` or `tool.poetry`.
- `--format porcelain` prints warnings and errors to stderr, which used to stay
  empty unless the configuration was invalid. Stdout is unchanged: scripts that
  merge the two (`2>&1`) should read stdout alone.
- Many of Creosote's internals have changed, including function names, arguments
  and return values. There was never a guarantee that changes to internal
  functions are tracked, or can easily be mapped from one release to the next.

</details>

<details>
<summary>creosote 4.x to 5.x</summary>

Release PR: [#363](https://github.com/fredrikaverpil/creosote/pull/363)

- Python 3.10 or later is required.

</details>

<details>
<summary>creosote 3.x to 4.x</summary>

Release PR: [#265](https://github.com/fredrikaverpil/creosote/pull/265)

- Python 3.9 or later is required.

</details>

<details>
<summary>creosote 2.x to 3.x</summary>

Release:
[v3.0.0](https://github.com/fredrikaverpil/creosote/releases/tag/v3.0.0)

Creosote was updated to 3.0.0 because the way arguments were supplied has
now changed. This also brings `pyproject.toml` configuration support.

### Argument name change

The argument naming has changed:

| 2.x argument name | 3.x argument name |
| ----------------- | ----------------- |
| `--exclude-deps`  | `--exclude-dep`   |
| `--paths`         | `--path`          |
| `--sections`      | `--section`       |

### Multiple argument values

With creosote 2.x, you were able to provide multiple values following some
arguments, example:

```bash
creosote -p file1.py file2.py
```

With creosote 3.x, you must now provide multiple arguments as a key/value pair:

```bash
creosote -p file1.py -p file2.py
```

This new creosote 3.x behavior applies to the following 3.x CLI arguments:

- `--venv`
- `--exclude-dep`
- `-p` or `--path`
- `-s` or `--section`

</details>

## 👩‍🔬 Development/debugging info

### Contributions

You are welcome to open a PR to improve or enhance Creosote. This project uses
[mise](https://mise.jdx.dev) to run linting, formatting, testing.

```sh
# List tasks
mise tasks

# Run task
mise run <task>

# Run all checks
mise run
```

Creosote is written and primarily tested against the
[oldest supported Python version](https://devguide.python.org/versions/).
However, since Creosote is meant to also work on all supported Python versions,
tests will run for all these versions too. See the
[CI workflow](.github/workflows/ci.yml) for details.

### Install in-development builds

You can run in-development versions of Creosote.

#### uv

```bash
# Creosote build from main branch
uv tool install --force git+https://github.com/fredrikaverpil/creosote.git@main
creosote --venv .venv
uv tool uninstall creosote

# Creosote build from PR #123
uv tool install --force git+https://github.com/fredrikaverpil/creosote.git@refs/pull/123/head
creosote --venv .venv
uv tool uninstall creosote
```

#### pipx

```bash
# Creosote build from main branch
pipx install --suffix=@main --force git+https://github.com/fredrikaverpil/creosote.git@main
creosote@main --venv .venv ...
pipx uninstall creosote@main

# Creosote build from PR #123
pipx install --suffix=@123 --force git+https://github.com/fredrikaverpil/creosote.git@refs/pull/123/head
creosote@123 --venv .venv ...
pipx uninstall creosote@123
```

#### install from source

```bash
git clone https://github.com/fredrikaverpil/creosote.git
cd creosote
uv sync --all-groups
source .venv/bin/activate
creosote --venv .venv
```

### 🚀 Releasing

After merging to `main`, release-please opens or updates a release PR, which
also bumps the version in `.pre-commit-config.yaml`.

1. Review the version and changelog changes made by release-please.
2. Merge the release PR. release-please then creates
   [a release](https://github.com/fredrikaverpil/creosote/releases), which
   triggers the `publish` workflow.
3. Approve the `publish` workflow run to deploy the release onto PyPI.

## 📰 Creosote in the "news"

Because it makes me happy to see this tool can help others! 🥰

- [Creosote - Identify unused dependencies and avoid a bloated virtual environment](https://www.reddit.com/r/Python/comments/11n717z/creosote_identify_unused_dependencies_and_avoid_a/)
  — Reddit
