# Private TinyD integration prerequisites

The TinyD repository is private. GitHub Actions in this repository cannot reuse a repository-scoped secret configured in Nexus AI or another repository.

To enable the real integration job:

1. Create or select a fine-grained GitHub token with read-only **Contents** access to `NoShower1Life-Built/TinyD`.
2. Add it under this repository's **Settings → Secrets and variables → Actions → Secrets** as `TINYD_REPO_READ_TOKEN`.
3. Add an Actions repository variable named `TINYD_INTEGRATION_ENABLED` with value `true`.
4. Push a commit or rerun the CI workflow.

The integration job checks out the pinned TinyD revision, runs its PostgreSQL/RLS migrations, starts the API and worker with a restricted database role, and exercises an actual execution/replay/verification round-trip. If the variable is unset, the job is skipped and is not reported as a qualification pass.
