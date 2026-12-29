# GitOps operations

## Authority model

- Git is the desired-state authority for all ELP environments.
- GitHub Actions validates, builds, scans, and publishes immutable OCI image digests to GHCR.
- Cosign signs image digests using GitHub OIDC keyless signing.
- CI proposes a dev digest as a pull request; merging changes desired state.
- ArgoCD alone reconciles Kubernetes workloads from Git.
- Helm supplies one chart with separate environment values.
- TinyD remains the execution authority. This deploys only the ELP API gateway; it creates no scheduler, worker, event ledger, or PostgreSQL database.

## Required GitHub configuration

1. Keep the default branch named main and the existing CI workflow named exactly CI.
2. Add a fine-grained repository secret named `GITOPS_PR_TOKEN` with Contents: Read and write and Pull requests: Read and write. The workflows use this token to create GitOps PRs and trigger required PR checks; the default `GITHUB_TOKEN` does not trigger downstream workflows for PRs it creates. Also allow Actions to write packages for image publication.
3. Ensure GHCR is pullable by Kubernetes nodes. For private packages, create a read-only registry pull secret in each target namespace and set `imagePullSecrets` in that environment's values file to the secret name; alternatively make the package public.
4. Create GitHub Environments named staging and production. Configure required reviewers on production and optionally staging. These gates run before promotion PR creation.
5. Protect main with required CI and GitOps Validation checks and require review for GitOps PRs.

The workflows do not configure environments, reviewers, or branch protection.

## Cluster bootstrap

Install ArgoCD using its official installation procedure. Configure its repo-server with read-only repository access if the repository is private. Do not commit Git credentials.

Before applying the root Application:

1. Set config.tinydBaseUrl in all three environment values files to the real TinyD API URL reachable from the cluster.
2. Run CI on main and merge the generated dev image update PR.
3. Create the target namespaces before creating their runtime secrets:\n\n   ```sh\n   kubectl create namespace elp-dev --dry-run=client -o yaml | kubectl apply -f -\n   kubectl create namespace elp-staging --dry-run=client -o yaml | kubectl apply -f -\n   kubectl create namespace elp-production --dry-run=client -o yaml | kubectl apply -f -\n   ```\n\n   Then create a Kubernetes Secret named `elp-runtime` in each namespace using your secret manager. Required keys:
   - NEXUS_INTERNAL_TOKEN: trusted Nexus-to-gateway credential, at least 32 bytes.
   - TINYD_NEXUS_SERVICE_SECRET: gateway-to-TinyD service JWT secret, at least 32 bytes and distinct from the Nexus token.
   Use an external secret manager where available. Never commit secret values.
4. Ensure network access from ELP to TinyD and from Nexus to ELP through the chosen ingress or service exposure.

Apply the root Application:

```sh
kubectl apply -f deploy/argocd/bootstrap/root-application.yaml
```

The root Application discovers all three child Applications. They create namespaces and reconcile the Helm release. Helm intentionally fails closed if an image digest or TinyD URL is absent.

## Promotion flow

1. Successful CI on main triggers image publication, Trivy high/critical scanning, and Cosign signing.
2. The workflow opens a dev GitOps PR with the exact image digest. Merge it; ArgoCD reconciles dev.
3. Run Promote GitOps Release for staging with the exact digest currently recorded in dev. After the staging GitHub Environment gate, a staging PR is opened. Review and merge it; ArgoCD reconciles staging.
4. Run Promote GitOps Release for production with the exact digest recorded in staging. Production approval applies if configured. Review and merge the PR; ArgoCD reconciles production.

The same immutable digest is promoted between environments; no latest tag is deployed.

## Rollback

Run Roll Back GitOps Release, select the target environment, and provide a digest previously recorded in that environment's Git history. The workflow validates the historical digest and opens a rollback PR. After review and merge, ArgoCD reconciles the restored digest.

For automated-sync Applications, use Git revert or the rollback workflow rather than imperative ArgoCD rollback. Application rollback does not reverse database migrations; schema changes need a separate backward-compatible migration strategy.

## Verification boundaries

- Existing CI remains responsible for lint, unit tests, dependency audit, and Docker build.
- GitOps Validation runs Helm lint and renders all three environments.
- Image publication runs only after successful CI on main; feature branch CI does not publish.
- Check ArgoCD sync and health after each merge.
- Helm rendering does not prove a cluster deployment, network reachability, TinyD readiness, secret correctness, or production availability.
- Cluster provisioning, ArgoCD installation, repository credentials, GitHub approvals, secrets, ingress, and the TinyD endpoint remain operator-provisioned prerequisites.
