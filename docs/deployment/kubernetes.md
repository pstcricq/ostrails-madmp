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

    `<file>` holds the values of that cluster. The namespace `STACK_NAME` exists already, the account of the context may create Deployments, Services, Ingresses, Secrets, ConfigMaps, PersistentVolumeClaims and Jobs in it (the `edit` role is enough), and the cluster pulls the madmp image from `MADMP_IMAGE`, which must be there: `deploy.sh` reads it from its registry with docker's client, before anything is applied. Nothing is built, and the context is always named, never the current one.

## The charts

Plain manifests assembled by kustomize, no Helm.

```text
kubernetes/
├── k3d.yaml                    the local cluster
├── charts/
│   ├── kustomization.yaml      base + components + template, the part-of label on everything
│   ├── base/                   the services, their image versions, without any value
│   │   ├── dmp-api.yaml             Deployment (wait-for-dmp-db, dmp-postgres-prepare, dmp-api), Service, Ingress
│   │   ├── dsw-minio-prepare.yaml   Job
│   │   ├── dsw-server.yaml          Deployment, Service, Ingress
│   │   ├── dsw-docworker.yaml       Deployment
│   │   ├── dsw-server-prepare.yaml  Job
│   │   └── dsw-client.yaml          Deployment, Service, Ingress
│   ├── components/             the servers the stack may run itself
│   │   ├── dmp-database/       PVC, Deployment, Service
│   │   ├── dsw-database/       PVC, Deployment, Service
│   │   └── storage/            MinIO: PVC, Deployment, Service, Ingress
│   └── templates/              the holes ${KEY}, filled in a copy at each build
└── scripts/
    ├── render.sh               the objects, built from the values
    ├── prepare.sh              k3d only: image, import, namespace, then deploy.sh
    └── deploy.sh               any cluster: Secret, apply, wait, prepare DS Wizard, open it
```

Each service names the version of its image, the one of `compose.yaml`, and unit tests compare them. `base/` holds no value: no URL, no password, no namespace, `placeholder` for the madmp image's tag and the hosts. The pods read their values from two objects, by the keys of `.env.example`: the ConfigMap `madmp-config` for the variables, the Secret `madmp-secrets` for the secrets. The ConfigMap's name carries a hash of its content, so a changed value restarts the pods that read it.

## The objects

`render.sh` builds the objects of the stack and prints them, without reaching a cluster:

1. **the values**: every key of `.env.example` set, the names in `STACK_SERVERS`, and the address of each database in step with them;
2. **the template**, filled in a temporary copy of the charts: the components of the servers the stack does not run left out, the ingress hosts read from the URLs;
3. **the build** by kustomize, no `placeholder` left.

The errors of a step are named together, before anything else is done. A unit test checks that no secret is in the template, which would put it in the ConfigMap.

| Command | What it does with the objects |
|---|---|
| `make k8s-check`, on this machine and in the CI | checks each one with kubeconform `-strict`, against the schemas of Kubernetes 1.30.10, the version `k3d.yaml` runs |
| `make k8s-up`, on k3d | deploys them |
| `deploy.sh`, on any cluster | deploys them |

A deployment does not need kubeconform, nor its schemas to download.

```text
Summary: 23 resources found parsing stdin - Valid: 23, Invalid: 0, Errors: 0, Skipped: 0
```

*With every server in the stack, 23 objects; with every server outside it, 13.*

## The deployment

`deploy.sh <context>`, run by the job `k8s-deploy`, and by `prepare.sh` for `make k8s-up`:

```mermaid
flowchart TB
    check["render.sh: the objects;<br/>the image in its registry (but on k3d)"] --> ns{"namespace<br/>STACK_NAME exists?"}
    ns -- no --> stop["error, nothing applied"]
    ns -- yes --> secret["Secret madmp-secrets<br/>changed keys noted"]
    secret --> apply["delete the previous Jobs, apply the stack<br/>but DS Wizard's preparation and ingresses"]
    apply --> restart["restart the Deployments<br/>reading a changed secret"]
    restart --> wait{"every Deployment<br/>ready within 10 min?"}
    wait -- no --> undo["roll back the Deployments this run changed"]
    undo --> fail["error, with the events and logs to read"]
    wait -- yes --> bucket{"dsw-minio-prepare<br/>succeeds?"}
    bucket -- no --> fail
    bucket -- yes --> prepare{"dsw-server-prepare<br/>succeeds?"}
    prepare -- no --> kept["error, with its logs,<br/>nothing rolled back"]
    prepare -- yes --> open["apply DS Wizard's ingresses, summary"]
```

- **The Secret** is written from the environment to kubectl's standard input, never to a file, and applied by the server (`--server-side`): when an update is refused, `kubectl apply` alone can print the new secrets, in base64, and it keeps a copy of them in an annotation. A changed password of a PostgreSQL the stack runs is warned about: the server keeps the one it was created with.
- **On k3d**, `prepare.sh` restarts the DMP API when the id of the madmp image changed: its name and its tag stay the same. The image is built without a provenance attestation, which would give an unchanged checkout a new id at each build.
- **The wait** tries `kubectl rollout status` up to three times, since an API server may cut a watch early, and a Deployment that is not ready says why. The Jobs are asked for their state every 5 seconds, without a watch.
- **A failed Deployment** this run changed goes back to its previous version (`rollout undo`); one it did not change is waited for again.

### DS Wizard, prepared then opened

`dsw-server-prepare` runs [the three commands](../guide/dsw.md) of `make dsw-sync` at each deployment, once every pod is ready, on the new `dsw-server`. It is tried up to three times. The label `deploy-step` sets apart what comes last:

| `deploy-step` | Objects | Applied |
|---|---|---|
| none | everything else, the ingresses of the DMP API and of MinIO included | first |
| `prepare` | the Job `dsw-server-prepare` | once everything is ready |
| `open` | the ingresses of `dsw-server` and `dsw-client` | once `dsw-server-prepare` has succeeded |

- **On a first deployment**, neither DS Wizard's interface nor its API can be reached from outside until its demo accounts are deleted. MinIO is open before: `dsw-server-prepare` may download packages from it.
- **On the next ones**, both are open already, and stay open when it fails. The new versions stay too: nothing is rolled back. Fix what its logs name, then deploy again.
- **`DSW_ADMIN_USER` is an account for madmp alone**: when its password is changed in DS Wizard, `dsw-server-prepare` fails until `DSW_ADMIN_PASSWORD` is the same.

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
