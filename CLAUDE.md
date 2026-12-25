# Working on quando-esco

- **The repo is public and the bot knows where its owner lives and studies.** Everything tracked, commit messages included, uses invented lessons, rooms and hours, and Duomo as home. The real ones live only in `.env`, `data/` and `private/`.
- What the bot says, and when, was decided in [`docs/`](docs/2026-12-24-design.md): read the design before changing it. Two failures weigh more than any bug: writing so often that it gets muted, and showing a timetable as if it were live.
- Every sentence lives in `quando_esco/lang/`, in all languages. Code has the names only.
- Tests are offline: `uv run python -m unittest discover -s tests -t .`. When a service sends something new, its trimmed answer becomes a fixture first, then the code changes.
- Libraries: `pyproject.toml`, then `uv lock`. The image installs what `uv.lock` says.
- A merge in `main` publishes the image the server runs. How a version travels, and how to go back: *Update it* in the [README](README.md).
- Commit as `Achar0 <98092805+Achar0@users.noreply.github.com>`.
