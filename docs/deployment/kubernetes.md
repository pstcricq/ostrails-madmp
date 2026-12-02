# Kubernetes

The same stack on Kubernetes, for a local [k3d](https://k3d.io) cluster or any cluster: `kubernetes/`. Its [values](values.md) are in `kubernetes/.env`, copied from `.env.example`, its keys filled in, a variable of the environment replacing the one of the file.

=== "Local cluster, k3d"

    ```bash
    make k3d-up
    make k8s-up
    ```

    k3d runs Kubernetes 1.30.10 in docker containers, with Traefik as its ingress on `127.0.0.1:8090`: DS Wizard at <http://localhost:8090/wizard>, the DMP API at <http://localhost:8090/dmp-api>. `k8s-up` builds the madmp image and imports it into the cluster, creates the namespace, then deploys.

    The browser and the pods both reach the stack's own MinIO at `http://dsw-minio.localhost:8090`. The browser takes a name in `.localhost` for this machine. For the pods, `k3d.yaml` has the cluster's DNS answer with Traefik's address, and Traefik listen on 8090 in the cluster too. A cluster created from an earlier `k3d.yaml` has to be created again.

=== "Any cluster"

    ```bash
    uv run --env-file <file> bash kubernetes/scripts/deploy.sh <context of kubectl>
    ```

    `<file>` holds the values of that cluster. The namespace `STACK_NAME` exists already, the account of the context may create Deployments, Services, Ingresses, Secrets, ConfigMaps, PersistentVolumeClaims and Jobs in it (the `edit` role is enough), and the cluster pulls the madmp image from `MADMP_IMAGE`, which must be there: `deploy.sh` reads it from its registry with docker's client, before anything is applied. It needs Helm 4 and jq on the machine. Nothing is built, and the context is always named, never the current one.

## The chart

A Helm chart, its values read from the environment by `values.jq`.

```text
kubernetes/
├── k3d.yaml                    the local cluster
├── values.jq                   the values of the chart, read from the environment
├── chart/
│   ├── Chart.yaml
│   ├── values.schema.json      every value required, none empty, and their form
│   └── templates/
│       ├── _helpers.tpl             the checks, the checksum, DS Wizard opened last
│       ├── config.yaml              ConfigMap madmp-config, Secret madmp-secrets
│       ├── dmp-api.yaml             Deployment (wait-for-dmp-db, dmp-postgres-prepare, dmp-api), Service, Ingress
│       ├── dsw-minio-prepare.yaml   Job
│       ├── dsw-server.yaml          Deployment, Service, Ingress
│       ├── dsw-docworker.yaml       Deployment
│       ├── dsw-server-prepare.yaml  Job, run by Helm after the others
│       ├── dsw-client.yaml          Deployment, Service, Ingress
│       ├── dmp-postgres.yaml        PVC, Deployment, Service, with dmp-database in STACK_SERVERS
│       ├── dsw-postgres.yaml        PVC, Deployment, Service, with dsw-database
│       ├── dsw-minio.yaml           MinIO: PVC, Deployment, Service, Ingress, with storage
│       └── NOTES.txt                the addresses, printed at the end
└── scripts/
    ├── prepare.sh              k3d only: image, import, namespace, then deploy.sh
    └── deploy.sh               any cluster: the image in its registry, then helm upgrade --install
```

Each service names the version of its image, the one of `compose.yaml`, and unit tests compare them. The pods read their values from two objects, by the keys of `.env.example`: the ConfigMap `madmp-config` for the variables, the Secret `madmp-secrets` for the secrets. `values.jq` sorts the keys into the two: a unit test checks that every secret goes to the Secret, and nothing else. Each Deployment carries a hash of the values, so a changed one restarts the pods. Only `DSW_ADMIN_USER` and `DSW_ADMIN_PASSWORD` are left out of it: `dsw-server-prepare` alone reads them, and it runs at each deployment.

## The values

Helm checks the values before it builds anything, on this machine as on a cluster:

1. **the schema**, `values.schema.json`: every key of `.env.example` set but `STACK_NAME`, which is the namespace, the names in `STACK_SERVERS`, the ports, and a host in each URL;
2. **the servers**: the address of each database in step with `STACK_SERVERS`, the stack's own server when it runs it, another one otherwise.

The errors of the schema are named together; the one of the servers names the key and the server. Unit tests run the same schema on the values they give, without Helm.

| Command | What it does with the objects |
|---|---|
| `make k8s-check`, on this machine and in the CI | `helm lint --strict`, then checks each one with kubeconform `-strict`, against the schemas of Kubernetes 1.30.10, the version `k3d.yaml` runs |
| `make k8s-up`, on k3d | deploys them |
| `deploy.sh`, on any cluster | deploys them |

A deployment does not need kubeconform, nor its schemas to download.

```text
Summary: 24 resources found parsing stdin - Valid: 24, Invalid: 0, Errors: 0, Skipped: 0
```

*With every server in the stack, 24 objects; with every server outside it, 14.*

## The deployment

`deploy.sh <context>`, run by the job `k8s-deploy`, and by `prepare.sh` for `make k8s-up`, installs the release `madmp` of the chart in the namespace `STACK_NAME`, or upgrades it:

```mermaid
flowchart TB
    check["the image in its registry (but on k3d)"] --> ns{"namespace<br/>STACK_NAME exists?"}
    ns -- no --> stop["error, nothing applied"]
    ns -- yes --> values{"values<br/>accepted?"}
    values -- no --> stop
    values -- yes --> apply["helm upgrade --install: every object<br/>but DS Wizard's preparation and,<br/>on a first install, its ingresses"]
    apply --> wait{"every pod ready,<br/>dsw-minio-prepare done,<br/>within 10 min?"}
    wait -- no --> back["back to the previous revision,<br/>or a first install removed"]
    back --> fail["error"]
    wait -- yes --> prepare{"dsw-server-prepare<br/>succeeds?"}
    prepare -- no --> back
    prepare -- yes --> open["first install: DS Wizard's ingresses;<br/>the addresses"]
```

- **The Secret** is part of the release: Helm writes it from the values it reads on its standard input, never from a file, and prints none of them. Helm keeps each revision of the release in a Secret of the namespace, `sh.helm.release.v1.madmp.v<n>`, the values included: who may read the Secrets of the namespace may read them.
- **A changed value** restarts every pod that reads values. A changed password of a PostgreSQL the stack runs takes on the pods only: the server keeps the one it was created with. Change it there too (`ALTER USER`), or the stack cannot connect.
- **On k3d**, `prepare.sh` gives Helm the id of the madmp image, which restarts the DMP API when it changed: its name and its tag stay the same. The image is built without a provenance attestation, which would give an unchanged checkout a new id at each build.
- **The wait** is Helm's: each Deployment ready and each Job done, 10 minutes at most (`--wait-for-jobs --timeout 10m`).
- **The chart's fields win** over those kubectl wrote, the replicas `make k8s-down` set to zero for instance (`--force-conflicts`): a deployment brings the stack back as the chart describes it.
- **A failure** takes the whole release back to its previous revision, its Deployments, its ConfigMap and its Secret (`--rollback-on-failure`). A first install is removed, its disks kept: each PVC carries `helm.sh/resource-policy: keep`, which Helm never deletes.
- **What the chart no longer holds** is deleted by Helm, MinIO when `storage` leaves `STACK_SERVERS` for instance; its disk stays.

### DS Wizard, prepared then opened

`dsw-server-prepare` runs [the three commands](../guide/dsw.md) of `make dsw-sync` at each deployment, once every pod is ready, on the new `dsw-server`. It is tried up to three times. It is a hook of Helm, run after the other objects; the Job of the previous deployment is deleted first, this one kept with its logs.

| Objects | Applied |
|---|---|
| everything else, the ingresses of the DMP API and of MinIO included | first |
| the Job `dsw-server-prepare` | once everything is ready |
| the ingresses of `dsw-server` and `dsw-client` | on a first install, once `dsw-server-prepare` has succeeded; then with the rest |

- **On a first deployment**, neither DS Wizard's interface nor its API can be reached from outside until its demo accounts are deleted: both ingresses are hooks too, run after `dsw-server-prepare`. MinIO is open before: `dsw-server-prepare` may download packages from it.
- **On the next ones**, both are open already, and part of the release. When `dsw-server-prepare` fails, the release goes back to its previous revision, and DS Wizard stays open on it. Fix what its logs name, then deploy again.
- **`DSW_ADMIN_USER` is an account for madmp alone**: when its password is changed in DS Wizard, `dsw-server-prepare` fails until `DSW_ADMIN_PASSWORD` is the same.

### From a stack applied without Helm

Helm installs only objects it created. On a namespace where the stack runs without Helm, from an earlier version, the install stops at the first object already there. Delete the objects of the stack first, by the label they all carry, its disks included when their data is not needed:

```bash
kubectl --context <context> -n <namespace> get all,ingress,pvc,configmap,secret -l app.kubernetes.io/part-of=madmp
```

## Ingress

Each service reached from outside has an Ingress on the host of its URL, with the class `INGRESS_CLASS`:

| Ingress | Host from | Path |
|---|---|---|
| `dsw-client` | `DSW_CLIENT_URL` | `/wizard` |
| `dsw-server` | `DSW_API_URL` | `/wizard-api` |
| `dmp-api` | `DSW_API_URL` | `/dmp-api` |
| `dsw-minio` | `S3_URL` | `/`, when the stack runs MinIO |

DS Wizard's API and the DMP API are on the same host, and its interface can be too; MinIO has a host of its own. ingress-nginx refuses files over 1 MB by default: an annotation on `dsw-minio` lifts this limit, and the other controllers ignore it. `/health` is for the probes, inside the cluster. `dmp-api`, `dsw-server` and `dsw-client` keep answering five seconds after they are told to stop, while the ingress moves its requests to the new pod.

## Day to day

| | |
|---|---|
| `make k8s-ps` | the pods, their state and the last events |
| `make k8s-logs` | the logs, `s=<service>` for one, a task run as a Job such as `dsw-server-prepare` included, `n=<lines>` for the last ones of every pod |
| `make k8s-down` | every Deployment scaled to zero, disks, Secret and ConfigMap kept |
| `make k8s-reset` | the namespace and its disks deleted, after a confirmation |
| `make k3d-down` | the local cluster deleted |

These targets act on the k3d cluster. On another cluster, use kubectl with its context and the label every object carries: `-l app.kubernetes.io/part-of=madmp`.
