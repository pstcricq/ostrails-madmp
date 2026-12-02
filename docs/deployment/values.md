# Values

`.env.example` is for both stacks, Docker Compose and Kubernetes, and for the `make` targets. Each stack has its own copy of it, never committed:

```bash
cp .env.example .env               # Docker Compose, and the make targets
cp .env.example kubernetes/.env    # Kubernetes
```

**The rule:** every key is empty and yours to fill in, and what needs it names it when it is missing. Docker Compose leaves the last section, `INGRESS_CLASS`, empty. What is the same everywhere is not a key: the image versions, on each service of `compose.yaml` and of the chart, and the address DS Wizard sends a submitted document to, are written in the project. Above each key, the example file gives an example, or the command that makes or finds its value:

| An example marked | is for |
|---|---|
| `(docker)` | Docker Compose on this machine |
| `(k3d)` | the Kubernetes cluster of this machine |
| `(server)` | anywhere else; what is between `< >` is to replace |
| nothing | every case, with the stack's own servers |

A variable of the environment replaces the one of the file, key by key. Without a file, the environment gives them all, which is how a CI job runs.

## The keys

| Section | Key | This machine | Server |
|---|---|---|---|
| Stack | `STACK_NAME` | `madmp`, the compose project or the namespace | the same, or its namespace |
| | `STACK_SERVERS` | `dmp-database,dsw-database,storage` | the [servers it runs](index.md#a-target-runs-what-it-lacks), or `none` |
| | `MADMP_IMAGE`, `MADMP_TAG` | `madmp`, `local` | `ghcr.io/<owner>/madmp`, `sha-<commit>` |
| DMP API | `DMP_API_TEMPLATE_TOKEN`, `DMP_API_READ_TOKEN`, `DMP_API_WRITE_TOKEN` | `openssl rand -hex 24` | the same |
| DMP database | `DMP_DB_HOST`, `DMP_DB_PORT`, `DMP_DB_NAME` | `dmp-postgres`, `5432`, `dmp` | the same, or those of its own server |
| | `DMP_DB_USER`, `DMP_DB_PASSWORD` | `dmp`, `openssl rand -hex 24` | the same, or those of its own server |
| DSW | `DSW_CLIENT_URL` | `http://localhost:8080/wizard` under Docker, `:8090` on k3d | `https://<host>/wizard` |
| | `DSW_API_URL` | `http://localhost:3000/wizard-api` under Docker, `:8090` on k3d | `https://<host>/wizard-api` |
| | `DSW_ADMIN_USER`, `DSW_ADMIN_PASSWORD` | `madmp-admin@example.com`, `openssl rand -hex 24` | its administrator |
| | `DSW_SECRET` | `openssl rand -hex 16`, exactly 32 characters | the same |
| | `DSW_RSA_PRIVATE_KEY` | `openssl genrsa -traditional 4096`, between double quotes | the same |
| DSW database | `DSW_DB_HOST`, `DSW_DB_PORT`, `DSW_DB_NAME` | `dsw-postgres`, `5432`, `dsw` | the same, or those of its own server |
| | `DSW_DB_USER`, `DSW_DB_PASSWORD` | `dsw`, `openssl rand -hex 24` | the same, or those of its own server |
| DSW storage | `S3_URL` | `http://dsw-minio.localhost:9000` under Docker, `:8090` on k3d | `https://<s3-host>`, the stack's MinIO or another server |
| | `S3_BUCKET`, `S3_USER`, `S3_PASSWORD` | `dsw`, `dsw`, `openssl rand -hex 24` | those of its own server |
| Kubernetes only | `INGRESS_CLASS` | `traefik` on k3d, empty under Docker | the cluster's, from `kubectl get ingressclass` |

The names and accounts of the databases are written at their first start, and the files stay in their bucket: on a stack that already runs, keep those values.

A key ending in `_USER`, `_PASSWORD`, `_SECRET`, `_TOKEN` or `_PRIVATE_KEY` is a **secret**: printed as `set` by `make config`, and written in the Secret on Kubernetes. DS Wizard's database account and the S3 one go into connection URLs: letters, digits, `-` and `_` only.

## How Docker Compose reads them

Every variable of `compose.yaml` is written `${NAME:?}`: compose names each one that is unset or empty, `STACK_NAME` first and alone, then all the others at once, and starts nothing. `.env` follows compose's own syntax: a value on several lines goes between double quotes, and one holding a `$` between single quotes, else compose reads a variable there.

Unit tests keep the files in step: `.env.example` holds every key `compose.yaml`, the chart and the commands read, and nothing else; every key is empty and has its examples above it, one for every case or one for each.

No key has a default value: a default address is one deployment's address baked into every other.

## For the madmp commands

The `madmp` commands read the same keys from the environment, each only those it needs, and each names every one that is missing. Make adds those of `.env` when it exists, or `kubernetes/.env` for the `k8s-*` targets, read by `uv run --env-file`, a variable of the environment replacing the one of the file. `ENV_FILE=<file>` names another file, and `ENV_FILE=` none. `make config` prints what they read, the secrets masked:

```bash
make config                               # the settings the commands read
make dsw-sync                             # the DS Wizard of the compose stack
make dsw-sync ENV_FILE=kubernetes/.env    # the DS Wizard of the k3d stack
```

A stack's `.env` names its servers as the stack's containers reach them, `dmp-postgres` for instance, which this machine does not resolve: the `store` commands are run by `dmp-postgres-prepare` inside the stack. The `dsw` commands are run by `dsw-server-prepare` there too, and can be run again from outside, through the published addresses. To run the `store` commands or `api-serve` on a database this machine reaches, `DMP_DB_HOST` replaces that one name: `DMP_DB_HOST=localhost make store-migrate`.

## How Kubernetes reads them

The `k8s-*` targets read `kubernetes/.env` the way the other targets read `.env`, with `uv run --env-file`: a variable of the environment replaces the one of the file, and without a file the environment gives them all, which is how the CI and the CD run.

`kubernetes/values.jq` gives them to Helm, an unset or empty one left out, and the chart checks them before anything is built:

1. **Every key of `.env.example` is set**, but `STACK_NAME`, the namespace.
2. **`STACK_SERVERS`** is `none`, or a list of the three names; each port is a number, each URL has a host.
3. **The address of each database** goes with it: `DMP_DB_HOST=dmp-postgres` without `dmp-database` is refused, for instance.

```text
Error: values don't meet the specifications of the schema(s) in the following chart(s):
madmp:
- at '': missing property 'INGRESS_CLASS'
- at '/config': missing property 'DMP_DB_NAME'
```

Every error of the schema is reported at once, so a fresh target is fixed in one pass.
