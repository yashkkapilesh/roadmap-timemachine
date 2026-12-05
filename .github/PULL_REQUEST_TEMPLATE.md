## What does this change?

<!-- One or two sentences. Link the issue if there is one. -->

## Checklist

- [ ] `ruff check .` and `python -m pytest -q` pass
- [ ] New aliases, statuses or change rules come with tests (rows that should and should not match)
- [ ] If outputs changed: regenerated `examples/output/` (`cd examples && roadmap-timemachine report snapshots --name "Taskline roadmap" --out-dir output -q`)
- [ ] No runtime dependencies added (stdlib only)
- [ ] CHANGELOG.md updated under "Unreleased"
