# Release Checklist

- Confirm the intended version and review the local diff.
- Run backend/frontend quality gates, `uv build`, artifact audit, and clean-install verifier.
- Confirm `LICENSE` and `THIRD_PARTY_NOTICES.md` are present in the source distribution.
- Scan the proposed public diff for credentials, databases, local paths, build outputs, and reports.
- Obtain explicit Git author name/email approval before creating any public commit.
- Obtain explicit GitHub owner/repository approval before creating a remote, push, tag, release, or upload.
- Record CI proof before considering a release candidate accepted.
