# CI and CD

The same pipeline runs on GitHub Actions and on GitLab CI, one job per make target of the same name, and one per stack, `docker` and `k8s`, so a red job is reproduced on a laptop with the make targets it runs. Both check, publish, and deploy by hand.

```mermaid
flowchart LR
    subgraph checks["Checks, in parallel"]
        direction LR
        lint["lint"]
        pc["pre-commit"]
        val["validate-rules<br/>validate-projects<br/>validate-models<br/>validate-frozen"]
        pkg["packages-generate"]
        tu["test-unit"]
        cov["test-coverage"]
        du["docker"]
        ks["k8s"]
        docs["docs-build"]
    end
    checks --> img["image-publish"]
    checks --> pages["docs-publish<br/>GitHub"]
    img --> gitlab["k8s-deploy<br/>GitLab, by hand"]
    checks -- "run by hand, deploy ticked" --> github["k8s-deploy<br/>GitHub"]
```

![A run of the GitHub CI](../assets/screenshots/ci-run.png)

*A run on GitHub, before the jobs `docker`, `k8s` and `test-coverage` had these names: the checks first, the image after everything.*

## The jobs

| Job | Checks or does | GitHub | GitLab |
|---|---|---|---|
| `lint` | ruff on the Python, shellcheck on every script | ✓ | ✓ |
| `pre-commit` | every hook on every file | ✓ | ✓ |
| `validate-rules`, `-projects`, `-models`, `-frozen` | the definitions; `frozen` against where the change left its base | ✓ | ✓ |
| `packages-generate` | every project version's two packages, built and checked | ✓ | ✓ |
| `test-unit` | the tests that need only the repository | ✓ | ✓ |
| `test-coverage` | the unit and integration tests, against a PostgreSQL, the API and the image; fails under 95% of the lines | ✓, each file in the summary of the run | ✓, the total shown by GitLab |
| `docker` | `docker-up` twice, the test stack under Docker Compose, then `test-smoke` | ✓ | ✓, on a dind daemon |
| `k8s` | `k8s-check`, the objects built and checked; then `k3d-up` and `k8s-up` twice, the test stack on a k3d cluster, and `test-smoke` | ✓ | ✓, on a dind daemon |
| `docs-build` | this site, `mkdocs build --strict` | ✓ | ✓ |
| `image-publish` | the madmp image, amd64 and arm64, after every check | ghcr.io | the project's registry |
| `docs-publish` | this site on GitHub Pages, from `main` | ✓ | |
| `k8s-deploy` | the stack on the cluster of the environment `development` | by hand, `main`, skipped otherwise | by hand, `main` |

Each stack is started twice, `dsw-server-prepare` with it: the second time, it downloads what is published, by links into MinIO, and changes nothing. Its logs are printed. Then [the smoke tests](../development.md#the-smoke-tests) follow a researcher on it. On GitLab, they run in a container on the network of the dind daemon, where the stack publishes its ports.

## Shared rules

- **Locked versions.** A job that needs the environment installs it with `uv sync --locked`, which fails when `uv.lock` no longer matches `pyproject.toml`, and `UV_LOCKED` keeps every `uv run` of the make targets on the committed `uv.lock`.
- **Generated test values.** A test stack's secrets are generated with openssl at each run, and masked in the logs on GitHub; the addresses differ per target, set in the jobs of each.
- **Report, or act.** The checks run in parallel and each names its own culprit; what writes outside the repository (the image, the site, a deployment) waits for every check.
- **On failure, the logs.** A failed stack job prints `make docker-ps docker-logs n=50` or `make k8s-ps k8s-logs n=30`.

## When they run

| | GitHub | GitLab |
|---|---|---|
| pull or merge request | the checks | the checks |
| push to `main` | the checks, the image, the site | the checks, the image, `k8s-deploy` by hand |
| tag `vX.Y.Z` | the checks, the image tagged `vX.Y.Z` | the same |
| by hand, **Run workflow** | the checks, then `k8s-deploy` on `main` with `deploy` ticked | |

`validate-frozen` compares a pull request with where it left its base, a push to `main` with the commit it moved the branch from, and anything else with the default branch.

## The CD

`k8s-deploy` runs `kubernetes/scripts/deploy.sh` with `MADMP_TAG=sha-<commit>`, the image the GitHub CI published for the same commit. While it is not there, the job stops before applying anything. The deployment ends with `dsw-server-prepare`: the administrator, the packages of this commit's definitions, the submission service.

| | GitHub | GitLab |
|---|---|---|
| Started | by hand: **Run workflow** on `main`, with `deploy` ticked | by hand, the job of a pipeline of `main` |
| Otherwise | skipped, and the run stays green | waits for its button |
| After | every check | every check and the image |
| Values | the variables and the secrets of the environment `development` | the protected variables of the environment `development`, the secrets masked |
| Cluster | the secret `KUBECONFIG`, the content of a kubeconfig, its current context | the File variable `KUBECONFIG`, its context `gitlab-deploy` |

On both, two deployments of `development` never overlap, and the kubeconfig is the one of a deploy account with the `edit` role on its namespace. The values are the keys of `.env.example`, but `MADMP_TAG`, which the job sets. A missing one stops the job before anything is applied.

!!! warning "One platform per cluster"

    Set the values of a cluster on one platform only: each would replace what the other deployed. Without them, the job of the other deploys nothing.

Because the image, the packages and the definitions copied into the database all come from one commit, what DS Wizard offers, what the database judges and what the API runs never disagree.

## Running the CI on a laptop

```bash
make ci
```

`lint`, `pre-commit`, `validate-all`, `packages-generate`, `test-coverage`, `k8s-check` and `docs-build`, in this order: everything the CI checks without starting a stack. `k8s-check` reads the environment, then `kubernetes/.env`.
