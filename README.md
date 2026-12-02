# madmp

[![CI](https://github.com/pstcricq/ostrails-madmp/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/pstcricq/ostrails-madmp/actions/workflows/ci.yml) [![Python 3.12](https://img.shields.io/badge/python-3.12-3776AB?logo=python&logoColor=white)](https://www.python.org) [![uv](https://img.shields.io/badge/uv-0.12.5-DE5FE9?logo=uv&logoColor=white)](https://docs.astral.sh/uv/) [![Ruff](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json)](https://github.com/astral-sh/ruff) [![FastAPI](https://img.shields.io/badge/FastAPI-DMP%20API-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com) [![PostgreSQL 17](https://img.shields.io/badge/PostgreSQL-17-4169E1?logo=postgresql&logoColor=white)](https://www.postgresql.org) [![DS Wizard 4.31](https://img.shields.io/badge/DS%20Wizard-4.31-1F6FB2)](https://ds-wizard.org) [![Docker Compose](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)](compose.yaml) [![Kubernetes 1.30](https://img.shields.io/badge/Kubernetes-1.30-326CE5?logo=kubernetes&logoColor=white)](kubernetes) [![Image](https://img.shields.io/badge/image-ghcr.io%2Fpstcricq%2Fmadmp-2496ED?logo=docker&logoColor=white)](https://github.com/pstcricq/ostrails-madmp/pkgs/container/madmp) [![Documentation](https://img.shields.io/badge/docs-pstcricq.github.io-0b3d62?logo=materialformkdocs&logoColor=white)](https://pstcricq.github.io/ostrails-madmp/) [![License Apache 2.0](https://img.shields.io/badge/license-Apache%202.0-blue)](LICENSE)

Machine-actionable Data Management Plans (maDMPs) following the [RDA DMP Common Standard](https://github.com/RDA-DMP-Common/RDA-DMP-Common-Standard), extended by the [OSTrails Application Profile for maDMPs](https://docs.ostrails.eu/en/latest/commons/dmp/application-profile.html).

The full documentation, the case study and the technical guide, is at **<https://pstcricq.github.io/ostrails-madmp/>**.

The rules of a maDMP and the projects that use them are versioned files. From them, `madmp` builds the Knowledge Model and the document template a [DS Wizard](https://ds-wizard.org) instance needs, deploys that instance, and stores every DMP it submits in a database of its own, through an API that assesses each DMP against the rules it names.

## How it works

```mermaid
flowchart LR
    rules["<b>Rules</b><br/>RDA DCS, OSTrails profile<br/><i>definitions/rules/</i>"]
    projects["<b>Projects</b><br/>the rules versions each one pins<br/><i>definitions/projects/</i>"]
    model["<b>Model</b><br/>the pinned rules, merged"]
    packages["<b>DSW packages</b><br/>Knowledge Model<br/>document template"]
    dsw["<b>DS Wizard</b><br/>a researcher writes the DMP"]
    api["<b>DMP API</b><br/>assesses, stores"]
    db[("<b>DMP database</b><br/>PostgreSQL")]

    rules --> model
    projects --> model
    model -- "madmp packages generate" --> packages
    packages -- "madmp dsw publish" --> dsw
    dsw -- "submission service" --> api
    api --> db
    projects -- "madmp store sync" --> db
```

1. **Rules.** A standard at one version is one JSON file: the base standard, the RDA DMP Common Standard, and the extensions that tighten it, such as the OSTrails profile. An extension may only tighten what the base defines.
2. **Projects.** A project at one version is one YAML file, which pins the rules it is built from. A published version never changes: a change is a new version.
3. **Packages.** The pinned rules merge into one model, from which `madmp` builds a DS Wizard Knowledge Model, the questions, and a document template that renders the answers as a maDMP JSON document.
4. **DS Wizard.** The packages are published to the instance, and its submission service sends a document to the DMP API.
5. **DMP API.** Each document is assessed against the rules its metadata names, then stored version by version: a project's template DMP first, then the production DMPs filled from it.

## What is here

| | |
|---|---|
| [`definitions/rules/`](definitions/rules) | the rules, one JSON file per standard per version, `<standard>/<version>.json`, and `rules.schema.json` |
| [`definitions/projects/`](definitions/projects) | the projects, one YAML file per project per version, `<id>/<version>.yaml`, and `project.schema.json` |
| [`src/madmp/`](src/madmp) | the `madmp` command: validation, assessment, DS Wizard packages, DMP database, DMP API, DS Wizard instance |
| [`Dockerfile`](Dockerfile) | the madmp image, which serves the DMP API and runs any `madmp` command |
| [`compose.yaml`](compose.yaml) | the stack under Docker Compose, the DMP API and DS Wizard with their servers; [`compose.dev.yaml`](compose.dev.yaml) builds its madmp image from this checkout |
| [`.env.example`](.env.example) | the values of the stack, under docker and on Kubernetes, and of the make targets; copied to `.env` and to `kubernetes/.env`, its keys filled in |
| [`kubernetes/`](kubernetes) | the same stack on Kubernetes: its Helm chart (`chart/`), its values (`values.jq`), its scripts (`scripts/`) and its local cluster (`k3d.yaml`) |
| [`tests/`](tests) | the unit and integration tests, laid out like `src/madmp/`, the smoke tests, and the DMPs they assess (`tests/fixtures/`) |

## Requirements

- Python 3.12 and [uv](https://docs.astral.sh/uv/) 0.12.5
- make
- Docker, for the integration tests, the image and the stack
- kubectl, [Helm](https://helm.sh) 4, jq and [kubeconform](https://github.com/yannh/kubeconform), for the stack on Kubernetes, and [k3d](https://k3d.io) for its local cluster

## Quick start

```bash
make install
make validate-all
make packages-generate OUT=dsw-packages
```

`make install` sets up the locked environment in `.venv`, the `madmp` command and the git hooks. `make help` lists every target, `uv run madmp --help` every command.

To run the whole stack on this machine, DS Wizard and the DMP API with their servers, see [Deploy](#deploy).

## Commands

Each `madmp` command has a make target of the same name: `madmp store migrate` is `make store-migrate`. The targets that reach a server read their values from the environment, then from `.env`, or the file `ENV_FILE=<file>` names; a missing value is named, and nothing is done. `make config` prints the values they read, the secrets masked.

### Definitions

| | |
|---|---|
| `make validate-all` | every rules file and project against its schema and its path, the rules each project pins merged, and no published version changed since `origin/main` (`BASE=<branch or commit>`) |
| `make assess-conformance DMP=<file or directory>` | each DMP against the rules its `metadata.rules` pins |
| `make packages-generate` | the Knowledge Model and the document template of every project version, built and checked; `OUT=<directory>` writes them, `PROJECT=definitions/projects/<id>` limits them to one project |

`make validate-rules`, `validate-projects`, `validate-models` and `validate-frozen` each run one step of `validate-all`.

### DMP database and API

| | |
|---|---|
| `make store-migrate` | the tables of the DMP database, up to date |
| `make store-sync` | the definitions copied into it |
| `make api-serve` | the DMP API on http://127.0.0.1:8081/dmp-api, until stopped |

The stack runs these itself. Outside it, `DMP_DB_HOST` names a server this machine reaches, its database and its account existing beforehand. One on this machine, with the other values of `.env`:

```bash
docker run -d --name dmp-db -p 127.0.0.1:5432:5432 -e POSTGRES_DB=<DMP_DB_NAME> -e POSTGRES_USER=<DMP_DB_USER> -e POSTGRES_PASSWORD=<DMP_DB_PASSWORD> postgres:17.5
DMP_DB_HOST=localhost make store-migrate store-sync api-serve
```

Every request sends its token as `Authorization: Bearer <token>`:

| Route | Token | |
|---|---|---|
| `POST /dmp-api/templates` | `DMP_API_TEMPLATE_TOKEN` | the next version of a project's template DMP |
| `POST /dmp-api/productions` | `DMP_API_WRITE_TOKEN` | a new production DMP, filled from a template version |
| `POST /dmp-api/productions/<key>/versions` | `DMP_API_WRITE_TOKEN` | its next version |
| `GET /dmp-api/dmps/<key>` | `DMP_API_READ_TOKEN` or `DMP_API_WRITE_TOKEN` | the latest version, with its assessment |
| `GET /dmp-api/dmps/<key>/versions` | the same | every version, without its content |
| `GET /dmp-api/dmps/<key>/versions/<number>` | the same | one version |

### DS Wizard instance

| | |
|---|---|
| `make dsw-admin` | the administrator `DSW_ADMIN_USER`, created on a new instance, its demo accounts deleted |
| `make dsw-publish` | the packages of every project version the instance does not hold yet, uploaded; one it holds with another content refused (`PROJECT=` limits them to one project) |
| `make dsw-submission` | the submission service `madmp`, which sends a submitted document to the DMP API of the stack |
| `make dsw-sync` | the three above, in this order |

On both stacks, `dsw-server-prepare` runs these three at every start or deployment.

## Deploy

The stack runs the DMP API and DS Wizard, with the servers they need: a PostgreSQL for the DMPs, one for DS Wizard, and MinIO for DS Wizard's files. `STACK_SERVERS` says which of the three it runs, under Docker as on Kubernetes, on this machine as on a server; any other is outside the stack, at the address its values give.

```mermaid
flowchart LR
    browser(["Browser"]) --> client["dsw-client"]
    browser --> server["dsw-server"]
    browser -- "downloads" --> s3[("dsw-minio")]
    server --> dswdb[("dsw-postgres")]
    server --> s3
    worker["dsw-docworker"] --> dswdb
    worker --> s3
    server -- "submission" --> api["dmp-api"]
    clients(["API clients"]) --> api
    prepare["dmp-postgres-prepare<br/>migrate, sync"] --> dmpdb[("dmp-postgres")]
    prepdsw["dsw-server-prepare<br/>admin, publish, submission"] --> server
    api --> dmpdb
```

### Docker Compose

```bash
cp .env.example .env
```

Fill in every key but that of the last section, each with the example above it, or the command that makes its value: `(docker)`, `(k3d)` and `(server)` say which case an example is for. Then:

```bash
make docker-up
```

DS Wizard opens at http://localhost:8080/wizard, the DMP API at http://localhost:8081/dmp-api, its documentation at http://localhost:8081/dmp-api/docs.

| | |
|---|---|
| `make docker-up` | the madmp image built, the stack started, every service healthy, DS Wizard's administrator, packages and submission service in place |
| `make docker-ps` | the containers and their health |
| `make docker-logs` | the logs, `s=<service>` for one, `n=<lines>` for the last ones |
| `make docker-down` | the stack stopped, its data kept |
| `make docker-reset` | the stack and its data deleted |

### Kubernetes

```bash
cp .env.example kubernetes/.env
```

Fill in every key the same way, `(k3d)` for the local cluster. Without this file, the values come from the environment.

On a local [k3d](https://k3d.io) cluster:

```bash
make k3d-up
make k8s-up
```

The cluster's ingress listens on 127.0.0.1:8090: DS Wizard opens at http://localhost:8090/wizard, the DMP API at http://localhost:8090/dmp-api, its documentation at http://localhost:8090/dmp-api/docs.

Each deployment ends with `dsw-server-prepare`. On a first one, DS Wizard opens once it has succeeded.

The `k8s-*` targets act on this cluster only. On any other one, `deploy.sh` deploys the values of `<file>` with Helm. The namespace `STACK_NAME` exists beforehand, and the cluster pulls the madmp image from `MADMP_IMAGE`, found in its registry before anything is applied:

```bash
uv run --env-file <file> bash kubernetes/scripts/deploy.sh <context of kubectl>
```

| | |
|---|---|
| `make k8s-check` | the values and the chart checked by Helm, then the objects it builds against the Kubernetes schemas |
| `make k8s-up` | the madmp image built and imported into k3d, the stack deployed, DS Wizard prepared then opened |
| `make k8s-ps` | the pods, their state and the last events |
| `make k8s-logs` | the logs, `s=<service>` for one, a task such as `dsw-server-prepare` included, `n=<lines>` for the last ones |
| `make k8s-down` | the stack stopped, its disks kept |
| `make k8s-reset` | the stack and its disks deleted |
| `make k3d-up`, `make k3d-down` | the local cluster created, deleted |

## Image

```bash
make image-build
```

The image `madmp:local` (`IMAGE=<name>:<tag>`) serves the DMP API on port 8081 by default, and runs any `madmp` command given instead:

```bash
docker run --rm madmp:local madmp --help
```

## CI and CD

The same pipeline runs on GitHub and on GitLab, one job per make target of the same name, and one per stack, `docker` and `k8s`.

| | GitHub Actions | GitLab CI |
|---|---|---|
| Checks | lint, hooks, validation, packages, unit tests, unit and integration tests with their coverage | the same |
| Stacks | the jobs `docker` and `k8s`, each stack started twice on the runner, then `make test-smoke` | the same jobs on a dind daemon |
| Image | `ghcr.io/pstcricq/madmp:sha-<commit>`, amd64 and arm64 | the project's registry, same tags |
| Deploy | `k8s-deploy`, when the workflow is run by hand on `main` with `deploy` ticked, skipped otherwise | `k8s-deploy`, by hand on the default branch |

Each `k8s-deploy` reads its values in the environment `development` of its platform.

`make ci` runs every check of the CI but the stacks on this machine.

## Test

```bash
make test-coverage
make lint
```

`make test-coverage` runs the unit and integration tests, lists the lines they leave uncovered, and fails under 95%; `ARGS=--cov-report=html` also writes the report into `.venv/htmlcov`. `make test-unit` needs nothing but the repository. `make test-integration` starts a PostgreSQL with docker, and checks the DMP database, the API, the image, and the document each project version's template renders. `make test-smoke` follows a researcher on the stack running on this machine: an empty document refused, a filled one stored, then its next version. These versions are kept: run it on a test stack, `make docker-up` by default, or `make k8s-up` with `ENV_FILE=kubernetes/.env DMP_API=http://localhost:8090`. `make lint` checks the Python and the shell scripts, `make format` fixes what it can, `make pre-commit` runs every hook on every file.

## Documentation

```bash
make docs-serve
```

The site on http://127.0.0.1:8000, reloaded on save; `make docs-build` builds it into `site/`, every warning an error. The pages are under [`docs/`](docs), the code reference generated from the docstrings.

## Licence

Copyright 2026 Pierre St-Cricq dit Lompre (SOCIB), as part of the OSTrails project, funded by the European Union, grant agreement 101130187.

Apache 2.0, see [LICENSE](LICENSE). The DS Wizard stack derives from the DS Wizard team's deployment example, under the MIT License, see [NOTICE](NOTICE).
