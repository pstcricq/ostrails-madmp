# Deployment

The stack runs DS Wizard and the DMP API, with the servers they need. It is described twice, once for Docker Compose and once for Kubernetes, with the same services.

## The services

```mermaid
flowchart LR
    browser(["Browser"]) --> client["dsw-client<br/>web interface"]
    browser --> server["dsw-server<br/>DS Wizard API"]
    browser -- "downloads" --> s3[("dsw-minio<br/>object storage")]
    server --> dswdb[("dsw-postgres")]
    server --> s3
    worker["dsw-docworker<br/>renders documents"] --> dswdb
    worker --> s3
    server -- "submission" --> api["dmp-api<br/>madmp api serve"]
    clients(["API clients"]) --> api
    prepare["dmp-postgres-prepare<br/>migrate, sync"] --> dmpdb[("dmp-postgres")]
    prepdsw["dsw-server-prepare<br/>admin, publish, submission"] --> server
    api --> dmpdb
```

| Service | Image | Role |
|---|---|---|
| `dmp-postgres` | `postgres:17.5` | the DMP database, when the stack runs it |
| `dmp-postgres-prepare` | madmp | `madmp store migrate` then `madmp store sync`, once, before the API |
| `dmp-api` | madmp | the DMP API, port 8081 |
| `dsw-postgres` | `postgres:17.5` | DS Wizard's database, when the stack runs it |
| `dsw-minio` | `pgsty/minio` | DS Wizard's files, when the stack runs it |
| `dsw-minio-prepare` | `pgsty/mc` | creates DS Wizard's bucket on the stack's MinIO, or checks it exists on another server |
| `dsw-server` | `datastewardshipwizard/wizard-server:4.31.3` | DS Wizard's API, port 3000 |
| `dsw-server-prepare` | madmp | the steps of `make dsw-sync`, `madmp dsw admin`, `publish` then `submission`, at every start or deployment |
| `dsw-docworker` | `datastewardshipwizard/document-worker:4.31.0` | renders documents into the bucket |
| `dsw-client` | `datastewardshipwizard/wizard-client:4.31.0` | the web interface, port 8080 |

## A target runs what it lacks

The three servers are optional, on this machine as on a server. `STACK_SERVERS` names those the stack runs, separated by commas, or is `none`; any other is outside the stack, which reaches it at the address its values give:

| Server | In `STACK_SERVERS` | Its address when the stack runs it | Otherwise |
|---|---|---|---|
| DMP database | `dmp-database` | `DMP_DB_HOST=dmp-postgres` | a PostgreSQL outside |
| DS Wizard database | `dsw-database` | `DSW_DB_HOST=dsw-postgres` | a PostgreSQL outside |
| Object storage | `storage` | `S3_URL` on this machine at `dsw-minio.localhost`, on a server at a public address that leads to it | an S3 server outside, Ceph for example, its bucket created beforehand |

| For example | `STACK_SERVERS` | `S3_URL` |
|---|---|---|
| everything in the stack, on this machine | `dmp-database,dsw-database,storage` | `http://dsw-minio.localhost:9000` under Docker, `:8090` on k3d |
| everything in the stack, on a server | `dmp-database,dsw-database,storage` | `https://<address of MinIO>` |
| the two databases, and an S3 server outside | `dmp-database,dsw-database` | `https://<s3-host>` |
| everything outside | `none` | `https://<s3-host>` |

DS Wizard has one address for its files, `S3_URL`. It writes there, and signs the download links it gives the browser with it, host included: the same address works from the containers and from the browser, and no proxy may change the host. That is why MinIO on a server needs a public address, which `S3_URL` gives, see [Docker Compose](docker.md#minio-on-a-server). The bucket is created inside the stack, whatever `S3_URL` is.

## Two targets, one stack

| | Docker Compose | Kubernetes |
|---|---|---|
| Described in | `compose.yaml` | `kubernetes/charts/`, kustomize |
| Values | the environment, then `.env` | the environment, then `kubernetes/.env` |
| Optional servers | compose profiles, those of `STACK_SERVERS`, given by make | kustomize components, those of `STACK_SERVERS` |
| Start order | `depends_on`, health checks | init containers, Jobs, the steps of `deploy.sh` |
| DS Wizard opens | the interface, once prepared; its API, at once | the interface and its API, once prepared on a first deployment |
| Reached at | ports on `127.0.0.1` | an Ingress, by host and path |
| Data | named volumes | PersistentVolumeClaims |
| Check | `make test-unit`, then compose itself at each start | `make k8s-check` |
| Start on this machine | `make docker-up` | `make k8s-up`, on k3d |
| Deploy elsewhere | `docker compose up` with `compose.yaml` alone, on a docker host | `deploy.sh <context>`, by the job `k8s-deploy` or by hand |

`docker-up` and `k8s-up` are for this machine: they build the image, then start the stack. Elsewhere, whoever deploys, a person or a CD job, runs compose with the same file, or `deploy.sh`. The Kubernetes scripts follow one split: **render** builds the objects, **prepare** readies this machine (build the image, import it into k3d) then deploys, **deploy** only deploys.

## The madmp image

```bash
make image-build                     # madmp:local
docker run --rm madmp:local madmp --help
```

The `Dockerfile` installs the locked environment and the package in a build stage, then copies them, with the definitions, the licence and the notice, onto `python:3.12.16-slim-trixie`, its Python patch and its Debian release named, as a non-root user working in `/app`. Its default command serves the DMP API on `0.0.0.0:8081`.

| Where | Image |
|---|---|
| this machine | `madmp:local`, built by `docker-up` and `k8s-up` |
| CI, every push to `main` | `ghcr.io/pstcricq/madmp:sha-<commit>`, amd64 and arm64, and the GitLab project's registry |
| a version tag `vX.Y.Z` | the same, also tagged `vX.Y.Z` |

`MADMP_IMAGE` and `MADMP_TAG` choose the image the stack runs. The image carries the definitions of its commit, so `dmp-postgres-prepare` fills the database with exactly those, and `dsw-server-prepare` publishes their packages to DS Wizard.

## Next

- [Values](values.md): what each target reads, and how it is checked.
- [Docker Compose](docker.md) and [Kubernetes](kubernetes.md): each target in detail.
- [CI and CD](ci-cd.md): the pipelines on GitHub and GitLab.
- [Operations](operations.md): logs, updates, resets, troubleshooting.
