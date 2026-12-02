# Operations

What running the stack involves once it is up: looking at it, changing it, and what to do when something is off.

## Looking at it

| | Docker Compose | Kubernetes (k3d) |
|---|---|---|
| state | `make docker-ps` | `make k8s-ps`, with the last events |
| every log, last lines | `make docker-logs n=50` | `make k8s-logs n=50` |
| one service, followed | `make docker-logs s=dmp-api` | `make k8s-logs s=dmp-api` |
| the API | `curl http://localhost:8081/dmp-api/openapi.json` | `curl http://localhost:8090/dmp-api/openapi.json` |

The API logs one line per write, the DMP and what happened, never the document.

## Changing it

| To change | Do | What restarts |
|---|---|---|
| a rules file or a project | a **new version** file, then deploy | `dmp-api`, after `dmp-postgres-prepare` syncs the new definitions; `dsw-server-prepare` then publishes their packages |
| the code of madmp | a commit, then deploy the new image | `dmp-api` |
| the servers the stack runs | under compose, `make docker-down` first; then `STACK_SERVERS` and the addresses that go with it, and deploy. On Kubernetes, Helm deletes the objects of a server left out, its disk kept. Its data stays on that disk, and is not copied to the other | what reads the addresses |
| a variable (an address) | the value, then deploy | the services that read it; on Kubernetes, every service |
| a secret | the value, then deploy | the same |
| DS Wizard's version | the images of `dsw-server`, `dsw-docworker` and `dsw-client` in `compose.yaml` and in the chart of Kubernetes (`kubernetes/chart/templates/`), the last patch of each for the same release, then deploy | DS Wizard's three services; its server migrates its database |

Deploying again is always safe: what did not change is left running.

!!! warning "A database password is set once"

    A PostgreSQL the stack runs creates its account at its first start, with the password of that moment. Changing `DMP_DB_PASSWORD` or `DSW_DB_PASSWORD` later changes what the services send, not what the server expects: change it on the server too (`ALTER USER`), or the services cannot connect. On Kubernetes, nothing warns of it.

## Resetting

| | |
|---|---|
| stop, keep the data | `make docker-down`, `make k8s-down` |
| delete the data | `make docker-reset`, `make k8s-reset`, after a confirmation |
| delete the local cluster | `make k3d-down` |

DS Wizard creates its demo accounts again in a fresh database: `dsw-server-prepare` deletes them at the next start or deployment. After a reset on Kubernetes, DS Wizard opens only then.

## When something is off

| Symptom | Likely cause | Look at |
|---|---|---|
| compose says `required variable NAME is missing a value` | no `.env`, or an empty key in it | fill in `NAME` in `.env` |
| a download answers 403 | a proxy changed the host of the link | it keeps the `Host` header, and `S3_URL` is the address the browser uses |
| Helm refuses the values | a key missing, or a server and an address that do not go together | the message names each key |
| a Deployment `NOT READY` | the reason follows on the same line | `k8s-ps`, then `k8s-logs s=<service>` |
| `dsw-server-prepare` fails | the administrator, a package or the submission service | `make docker-logs s=dsw-server-prepare n=20` or `make k8s-logs s=dsw-server-prepare n=20`, then fix and start or deploy again |
| the API does not start | a value missing, or a database without a migration | its first log lines name it |
| Submit answers 404 | DS Wizard sends to another address than the API's | run `make dsw-submission` again |
| Submit answers 401 | the token DS Wizard sends is not `DMP_API_TEMPLATE_TOKEN` | run `make dsw-submission` again |
| Submit answers 422 | the plan does not hold up | the message lists every check to fix |
| Submit answers 400 | rules other than the project version's, or an unknown project version | `make store-sync` ran with the definitions of the template? redeploy the image of the same commit |
| a document cannot be downloaded | `S3_URL` does not resolve from the browser | locally, `127.0.0.1 dsw-minio.localhost` in `/etc/hosts` when the system does not know the name; on a server, its DNS |
| `dsw-publish` or `dsw-server-prepare` refuses a package | the instance holds that version with another content | raise the project's version |
| `validate-frozen` fails | a published version file was edited | revert it, add a new version |

## Backups

The data worth keeping is in the two PostgreSQL databases and the bucket. The definitions in the DMP database come from git and are synced again at every start; the DMPs exist nowhere else. Back the databases up as any PostgreSQL, with `pg_dump` from the server's container or the target's own backup, and the bucket with the target's S3 tools.
