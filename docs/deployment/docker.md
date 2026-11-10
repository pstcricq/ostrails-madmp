# Docker Compose

The stack under Docker Compose, for a laptop or a single docker host: `compose.yaml`. Its [values](values.md) are in `.env`, copied from `.env.example`, its keys filled in.

```bash
make docker-up
```

| | |
|---|---|
| DS Wizard | <http://localhost:8080/wizard> |
| DS Wizard API | <http://localhost:3000/wizard-api> |
| DMP API | <http://localhost:8081/dmp-api>, its documentation at `/dmp-api/docs` |
| MinIO | <http://dsw-minio.localhost:9000> |

Every port is published on `127.0.0.1` only. MinIO is reached at `dsw-minio.localhost` from the browser as from the containers, because DS Wizard hands the browser download links with the address it uses itself. The browser takes a name in `.localhost` for this machine, where port 9000 is published; for the containers, the name is an alias of `dsw-minio` on the stack's network. On a system that does not know the name, add `127.0.0.1 dsw-minio.localhost` to `/etc/hosts`.

## The files

| File | |
|---|---|
| `compose.yaml` | the services, the version of each image, every variable written `${NAME:?}`: compose stops when one is unset or empty |
| `compose.dev.yaml` | the madmp image built from this checkout, read by make along with `compose.yaml` |
| `.env` | the values, which compose reads itself |

`make docker-up` runs both files with the servers of `STACK_SERVERS`: `COMPOSE_PROFILES=<STACK_SERVERS> docker compose -f compose.yaml -f compose.dev.yaml up -d --wait --build`.

## How it starts

```mermaid
flowchart LR
    dmppg[("dmp-postgres")] -- healthy --> prepare["dmp-postgres-prepare"]
    prepare -- "completed" --> api["dmp-api"]
    minio[("dsw-minio")] -- healthy --> bucket["dsw-minio-prepare"]
    dswpg[("dsw-postgres")] -- healthy --> server["dsw-server"]
    bucket -- "completed" --> server
    server -- healthy --> worker["dsw-docworker"]
    server -- healthy --> prepdsw["dsw-server-prepare"]
    api -- healthy --> prepdsw
    prepdsw -- "completed" --> client["dsw-client"]
```

`up --wait` returns once every health check passes, and fails when a service exits with an error: the services that wait for it are not started. A container whose image or configuration changed is recreated, the others are left running.

The three servers are compose **profiles**, `dmp-database`, `dsw-database` and `storage`: a service with a profile starts only when `COMPOSE_PROFILES`, the variable compose reads, names it. make gives it the value of `STACK_SERVERS`, and `dsw-minio-prepare` reads `STACK_SERVERS` to create the bucket or to look for it. A service waits for a server only when it runs (`required: false`).

To change `STACK_SERVERS` on a running stack, run `make docker-down` first, which stops every service whatever its value, then `make docker-up`: compose leaves the server of a profile no longer named running.

### DS Wizard, prepared at every start

`dsw-server-prepare` runs [the three commands](../guide/dsw.md) of `make dsw-sync`, `madmp dsw admin`, `publish` then `submission`, from the madmp image, at each `up`. It goes through DS Wizard's API inside the stack, and stops at the first error. The second run changes nothing.

- **The web interface waits for it**: `dsw-client` starts once it has succeeded. An error makes `docker-up` fail, and `make docker-logs s=dsw-server-prepare n=20` gives its message. DS Wizard's API and the DMP API run. The interface does not open on a first start; on a running stack, it stays open unless its own image or configuration changed, then it starts once `dsw-server-prepare` has succeeded. Fix what the message names, then run `make docker-up` again.
- **A version is published once.** A Knowledge Model or a document template already published with another content is refused: give the project a new version.
- **`DSW_ADMIN_USER` is an account for madmp alone**: when its password is changed in DS Wizard, `dsw-server-prepare` fails until `DSW_ADMIN_PASSWORD` is the same.
- **On a new instance, the demo accounts are open until `dsw-server-prepare` has deleted them**, and stay open when it fails before that. On a server, open the public addresses once `docker compose up --wait` has succeeded.

## Day to day

| | |
|---|---|
| `make docker-ps` | the containers and their health |
| `make docker-logs` | the logs, `s=<service>` for one, `n=<lines>` for the last ones instead of following |
| `make docker-down` | the stack stopped, its volumes kept |
| `make docker-reset` | the stack and its volumes deleted, after a confirmation |

The data lives in three named volumes, `dmp-postgres-data`, `dsw-postgres-data` and `minio-data`, prefixed by `STACK_NAME`: another name is another stack with its own data.

## On another docker host

`compose.yaml` alone builds nothing: the madmp image is pulled from its registry, the one of the same commit as `compose.yaml`, which reads the same variables. On a remote docker host, with its own values in `.env` or in the environment, here its two databases and an S3 server outside:

```bash
export DOCKER_HOST=ssh://deploy@docker-host
export MADMP_IMAGE=ghcr.io/<owner>/madmp MADMP_TAG=sha-<commit>
export STACK_SERVERS=dmp-database,dsw-database
COMPOSE_PROFILES=$STACK_SERVERS docker compose up -d --wait
```

Without make, `COMPOSE_PROFILES` is given on the command, with the value of `STACK_SERVERS`. Without it, no server starts, and what needs one fails to reach it.

## MinIO on a server

With `storage` in `STACK_SERVERS`, `S3_URL` is the public address of MinIO, on a host of its own:

```text
browser ────────┐
                ├─→ https://<address of MinIO> ─→ reverse proxy ─→ 127.0.0.1:9000
DSW containers ─┘
```

- **The address** is reached from the browser and from the containers alike, over HTTPS.
- **The reverse proxy** sends everything at that host to `127.0.0.1:9000`, keeps the `Host` header as it is, and sets no limit on the size of a file. Another host in a link makes its signature wrong: MinIO answers 403.
- **The files** are backed up, the disk watched, MinIO updated.
- **DS Wizard uses MinIO's administrator**, `S3_USER`. On a public server, it should have an account of its own, limited to its bucket, which the stack does not create yet.

This was tested on one machine, with an address reached from both sides, without HTTPS. Where there is an S3 server already, use it.

## Limits

- **The ports are fixed**, 8080, 3000 and 8081, and 9000 with MinIO, on `127.0.0.1`: one stack per machine. On a server, a reverse proxy goes in front of them, and `DSW_CLIENT_URL`, `DSW_API_URL` and, with MinIO, `S3_URL` are its public addresses.
- **compose does not know the names of `STACK_SERVERS`**: a mistake in one starts no server, and what needs it fails to reach it.
- **DS Wizard's server is published for amd64 only**: an ARM machine emulates it, which Docker Desktop does by itself and Linux does with QEMU.
