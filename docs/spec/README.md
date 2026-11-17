# Spec copies

- `original/spec-rev73.md`: the group's "Roast Simulator — Physics Model Spec"
  ([web doc](https://claude.ai/artifact/5hgqxb3VpskNmkY1JXd8Sr)) exactly as it
  stood at revision 73 (last edited 2026-10-26), before implementation began.
  **Never edit it.** `spec-rev73.xml` is the raw export it was converted from,
  and `doc2md.py` is the converter. The doc's two interactive diagrams could
  not be exported and appear as placeholders.
- `spec.md`: our working copy, changed as implementation shows the spec needs
  to change. Each change is explained in [../LOG.md](../LOG.md).

See every change since the original:

```bash
git diff --no-index docs/spec/original/spec-rev73.md docs/spec/spec.md
```

The web doc has not been changed. Whether and when to carry these changes back
to it is the group's call.
