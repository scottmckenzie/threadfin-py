# threadfin-py

Python 3.12+ port of [Threadfin](https://github.com/Threadfin/Threadfin) (Go IPTV M3U proxy / EPG
mapper). Status and roadmap are in `README.md`; every Go behaviour that was kept, fixed or changed is
in `docs/PARITY_NOTES.md`.

## Python Version

Python 3.12 minimum (`requires-python` in pyproject.toml). Use modern syntax:
- `X | None` instead of `Optional[X]`
- `list[str]` instead of `List[str]`
- `dict[str, Any]` instead of `Dict[str, Any]`
- `tuple[int, str]` instead of `Tuple[int, str]`
- `type X = ...` for type aliases (Python 3.12)
- Match statements for enum/type dispatch where appropriate

## Manage packages

This project uses uv. Do not use pip, pip-tools, poetry, or conda.

- Add runtime dependency: `uv add <package>` (writes to `[project.dependencies]`)
- Add dev dependency: `uv add --dev <package>` (writes to `[dependency-groups]` per PEP 735)
- Remove dependency: `uv remove <package>`
- Sync environment from lockfile: `uv sync`
- Regenerate lockfile from constraints: `uv lock`
- Upgrade locked versions: `uv lock --upgrade`
- Commit `uv.lock` to version control (current uv guidance is to commit it for applications, CLIs, and libraries)

## Run code

Always use `uv run` to execute Python code and tools. Never call `python`, `pytest`, `ruff`, or other tools directly. They may not resolve to the project's virtual environment.

- Run a script: `uv run python script.py`
- Run a module: `uv run python -m module_name`
- Run a tool: `uv run pytest`, `uv run ruff check .`
- One-off tool (not a project dependency): `uvx <tool>`

## Test code

- Framework: pytest
- Run tests: `uv run pytest`
- Test files go in `tests/` at the project root
- Test file naming: `test_*.py`
- Test function naming: `test_*`
- No `__init__.py` needed in `tests/`
- Coverage: `uv add --dev coverage`, then `uv run coverage run -m pytest` and `uv run coverage report`

## Lint and format code

- Tool: ruff (handles both linting and formatting)
- Lint: `uv run ruff check .`
- Lint and auto-fix: `uv run ruff check --fix .`
- Format: `uv run ruff format .`
- Check formatting: `uv run ruff format --check .`
- Configuration lives in `pyproject.toml` under `[tool.ruff]`

## Check types

- Tool: pyrefly (migrated from mypy; ty is the alternative)
- Run: `uv run pyrefly check --min-severity=warn` (checks `src/`; without the flag, warnings do not
  fail it). Must report 0 diagnostics; CI runs it in the `lint` job
- Configuration lives in `pyproject.toml` under `[tool.pyrefly]`: the `strict` preset plus the
  stricter checks mypy's strict mode had

## Avoid these practices

- Do not create or activate virtual environments manually. uv manages `.venv/` automatically.
- Do not install packages globally or with `pip install`.
- Do not create `requirements.txt` for dependency management. Use `pyproject.toml` and `uv.lock`.
- Do not run `python setup.py` commands.
- Do not add dependencies to pyproject.toml by hand. Use `uv add`.
- If you must edit pyproject.toml directly, write dev dependencies under `[dependency-groups]` (PEP 735), not the legacy `[tool.uv.dev-dependencies]` table.

## Development Standards

### Git Workflow
- Branch names: `feature/description` or `fix/description`
- Commit messages: Follow conventional commits
- PR required before merge
- All CI/CD checks must pass
- Minimum 1 approval required

### Hosting and Actions
- The repo lives on a private Forgejo server (the `origin` remote): branches and pull requests go
  there. A push mirror copies it to public GitHub, so never commit on GitHub
- Never put the Forgejo server's address in a file, commit message, branch name or tag: it would become
  public. CI checks files and commit messages, and the templates in `.forgejo/default_merge_message/`
  leave out the link that Forgejo adds to merge commits
- Workflows stay in `.github/workflows/`, which both servers read. Never add `.forgejo/workflows/`:
  Forgejo would then ignore `.github/workflows/`
- `ci.yml` runs on both; keep it working as root and without `sudo` or `docker` (Forgejo's runner).
  `docker.yml` publishes to ghcr.io from GitHub only (`if: github.server_url == 'https://github.com'`)
- Pin every action to a full commit SHA, with the release tag in a comment:
  `uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1`. Never use a tag or branch
  (`@v7`, `@main`), which can be moved to different code
- Look up a release's SHA with `git ls-remote --tags https://github.com/<owner>/<repo> '<tag>*'` (use
  the `<tag>^{}` line if there is one), and update the SHA and the comment together

### Releases
1. Bump `__version__` in `src/threadfin/__init__.py` in a pull request (the only place it is set;
   `DB_VERSION` in `system.py` is the settings format, not the app version)
2. After the merge, with CI green, tag that commit on `main` and push the tag to `origin`:
   `git tag -a v1.2.3 -m v1.2.3 && git push origin v1.2.3`. The mirror takes it to GitHub, where
   `docker.yml` publishes the images `1.2.3` and `1.2`. It fails if the tag is not `v` + `__version__`
3. Create the GitHub release from the existing tag (never let GitHub create the tag)

### Testing Requirements
- Minimum 80% code coverage
- All critical paths must have tests

### API Standards
- RESTful endpoints only
- JSON request/response
- Use HTTP status codes correctly
- Version API endpoints: `/api/v1/`
- Document all endpoints with examples

## Setup and tests

    uv sync                                  # .venv from pyproject.toml + uv.lock (Python 3.12)
    PYTHONDEVMODE=1 uv run pytest            # warnings are errors (pyproject.toml)
    uv run ruff check                        # rules in pyproject.toml; must pass
    uv run ruff format                       # `# fmt: skip` keeps hand-aligned tables
    uv run pyrefly check --min-severity=warn # types (src/); warnings fail too
    uv run coverage run -m pytest && uv run coverage report   # fails below 95% (lines + branches)

CI (`.github/workflows/ci.yml`) runs the same lint, format, type, test and coverage checks on every
pull request (on Forgejo) and push to `main` (on both servers), but skips the tests if only root
`*.md` files and `docs/` changed. It has tests on Python 3.12, 3.13, 3.14
and 3.15 and `ffmpeg` installed. Coverage is measured on 3.14 and 3.15 only (much slower before 3.14).

A commit that only reformats goes in `.git-blame-ignore-revs` (once it is on `main`).

Runtime dependencies are pydantic, starlette, uvicorn, jinja2 and python-multipart. Tests are 
`unittest.TestCase` classes run by pytest (web tests use Starlette's `TestClient`, which needs
`httpx2`; shared set-up in `tests/webfixture.py`, on pytest's `pythonpath`) and providers use
stdlib `urllib`; keep it that way unless there is a reason to add a dependency. One integration test
needs `ffmpeg`/`ffprobe`. htmx is vendored in `src/threadfin/static/` (no CDN: the UI must work offline).

## Scope decisions

- No stream buffer: `/stream/<id>` is an HTTP 302 to the provider URL.
- Backup channels (`x-backup-channel-1/2/3`) are used by request-based failover: when one client asks
  for the same stream `backup.failover.requests` times (default 3) within `backup.failover.seconds`
  (default 5), it is redirected to the next backup, staying on the last; a quiet gap of that length
  returns it to the main stream (`failover.py`, in memory only).
- No WebSocket UI: REST API + Jinja2/HTMX server-rendered pages. The Go WebSocket commands
  (`webserver.go`) are the feature inventory.
- Keep the ffprobe channel probe and store its results.
- Keep the existing JSON config formats (`~/.threadfin` compatible), including settings that no longer
  do anything (e.g. `ssdp`).
- Passwords are stored as scrypt hashes; Go's password hashes are accepted and replaced at the next
  successful login, after which the Go app cannot log that user in.
- Providers are http(s) URLs only (no local-file sources).
- No SSDP discovery.
- No HDHomeRun tuners as a channel source (`files.hdhr` is kept in the config but ignored). The
  HDHomeRun *emulation* that Plex / Emby / Jellyfin talk to stays.
- No binary self-update (`ThreadfinAutoUpdate` is kept in the config but ignored).
- Unnamed channels are skipped and reported; apostrophe and double-quote name bugs are fixed.

## Method: golden-file parity

Go harnesses in `tools/go_golden/` (`zz_*.go`, injected into a copy of the Go `src`, run with
`GOFLAGS=-mod=mod GOPROXY=direct GOSUMDB=off`) generate goldens from the real Go code into
`tests/golden/<area>/`. Regenerate with `tools/go_golden/run_<area>_golden.sh /path/to/Threadfin`
(needs Go and network access; on current macOS use Go 1.24+ with `GOTOOLCHAIN=local`, since
Go 1.22 binaries abort with "missing LC_UUID"). The Go `authentication` package keeps state in
globals, so `authdump` runs each case in its own process.

Python tests compare against the goldens; deliberate divergences are listed explicitly in the tests
and in `docs/PARITY_NOTES.md`.

When porting a new area: add a Go harness and goldens first, then the Python code and tests, then
record kept/fixed/changed behaviour in `docs/PARITY_NOTES.md` and update the status table in
`README.md`. After writing code, mutation-check it (patch a source string, run the tests, restore in
`finally`) to confirm the tests actually catch changes.

## Gotchas

- Go map iteration is random: never put order-dependent output in goldens (use at most one filter
  in random cases, unique channel numbers, compare sets).
- `build_xepg` replaces channel objects with copies: read from the returned dict/result.
- Go `%g` formatting, per-character `ToLower` and strict JSON typing are reproduced in `xepg.go_g`,
  `filters.go_lower` and `settings`.
