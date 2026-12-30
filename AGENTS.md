# Agent instructions

## e2e tests

Creosote runs on real projects in `e2e/`; background, verdicts and the project
tables are in [e2e/README.md](e2e/README.md).

On the current OS:

```sh
uv run e2e/run.py [project...]   # exit 1: the cross-check failed
git diff --stat e2e/expected     # outcomes that changed
```

On Linux, macOS and Windows, from a pushed branch (the workflow must be on the
default branch to be started by hand):

```sh
gh workflow run e2e --ref <branch>
gh run list --workflow e2e --branch <branch> --limit 1 --json databaseId -q '.[0].databaseId'
gh run watch <run-id> > /dev/null   # in the background; takes ~10 minutes
gh run view <run-id> --json jobs -q '.jobs[] | "\(.name) \(.conclusion)"'
```

Read only the problem lines of a failed run, never the whole log:

```sh
gh run view <run-id> --log-failed | grep -E 'disagree|probe could not|e2e/expected/.*\|'
```

Fetch a failed OS's expected files into place without reading them, then
review only what changed:

```sh
gh run download <run-id> -n e2e-<os> -D e2e/expected   # <os>: linux, macos, windows
git diff --stat e2e/expected
git diff e2e/expected/<project>.<os>.json
```

Triage every change with a verdict from e2e/README.md before committing it.
Commit expected files only when the change is explained. A Creosote bug gets
its own `fix:` pull request: a `test:` commit asserting today's wrong outcome
with a `BUG:` comment, then the `fix:` commit flipping it.

## Benchmarks

Run on changes touching import parsing, dependency parsing, venv scanning, or
resolving:

```sh
uv run benchmarks/run.py [imports deps venv resolve]
uv run benchmarks/run.py --compare main
```

`--compare <ref>` exports `src` from `<ref>` to a temporary folder and prints
side-by-side median timings against the current working tree, alternating
between the two (using the current `.venv`'s dependencies). `<ref>` must have
the internal APIs that the chosen stages call. Identical code can still differ
by 10%, and by more than 20% on a busy machine or in the smallest cases: re-run
before trusting a delta. Use `--runs N` to change the iteration count
(default 5).
