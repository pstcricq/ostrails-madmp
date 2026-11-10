# Architecture

One repository holds the data, the code that reads it, and the stack that runs it. This page is the map: what each part is, how a DMP travels between them, and where each part lives in the code.

## The parts

```mermaid
flowchart TB
    subgraph repo["Repository"]
        direction LR
        rules["definitions/rules/<br/>one JSON file per standard per version"]
        projects["definitions/projects/<br/>one YAML file per project per version"]
        code["src/madmp/<br/>the madmp command"]
    end
    subgraph stack["Stack"]
        direction LR
        dsw["DS Wizard<br/>server, client, document worker"]
        api["DMP API<br/>madmp api serve"]
        dmpdb[("DMP database<br/>PostgreSQL")]
        dswdb[("DSW database<br/>PostgreSQL")]
        s3[("Object storage<br/>S3")]
    end
    code -- "dsw publish, dsw submission" --> dsw
    code -- "store migrate, store sync" --> dmpdb
    dsw --> dswdb
    dsw --> s3
    dsw -- "submission service" --> api
    api --> dmpdb
```

| Part | What it is | Where |
|---|---|---|
| **Rules** | the maDMP standards as data: the RDA DMP Common Standard and the profiles that extend it | `definitions/rules/` |
| **Projects** | one file per project version: its identity and the rules versions it pins | `definitions/projects/` |
| **madmp** | one Python command, a group of subcommands per area | `src/madmp/` |
| **DS Wizard** | the DMP platform a researcher writes in, version 4.31 | `compose.yaml`, `kubernetes/` |
| **DMP API** | the only way into the DMP database: assesses every write, serves every read | `src/madmp/api/` |
| **DMP database** | every DMP version, with its assessment and the definitions it was judged by | `src/madmp/store/` |

## From a rule to a stored DMP

```mermaid
sequenceDiagram
    autonumber
    actor Steward as Data steward
    participant Repo as Repository
    participant CI as CI and CD
    participant DSW as DS Wizard
    actor Researcher
    participant API as DMP API
    participant DB as DMP database

    Steward->>Repo: a rules version or a project version
    CI->>Repo: validate all, build the packages, test
    CI->>DB: store migrate, store sync (dmp-postgres-prepare)
    CI->>DSW: admin, Knowledge Model, document template, service "madmp" (dsw-server-prepare)
    Researcher->>DSW: answers the questionnaire
    Researcher->>DSW: creates the document, clicks Submit
    DSW->>API: POST /dmp-api/templates, the maDMP JSON
    API->>API: assess against the rules its metadata names
    alt the document holds up
        API->>DB: next version of the project's template DMP
        API-->>DSW: 201, the key, the version, the assessment
    else it does not
        API-->>DSW: 422, every failing check
    end
```

The researcher never sees the rules, the steward never edits DS Wizard by hand, and nothing reaches the database without its assessment.

## The madmp command

Seven groups, each with its make target of the same name.

| Group | Commands | Reads | Writes |
|---|---|---|---|
| `config` | `show` | the environment | nothing, the settings printed, the secrets masked |
| `validate` | `rules`, `projects`, `models`, `frozen`, `all` | the repository, git | nothing |
| `assess` | `conformance` | DMP files | nothing |
| `packages` | `generate` | the repository | the two packages, with `--out` |
| `store` | `migrate`, `sync` | the repository | the DMP database |
| `api` | `serve` | the environment | serves the DMP API |
| `dsw` | `admin`, `publish`, `submission` | the repository | a DS Wizard instance |

Each command reads its values from the environment through one set of settings, `madmp.settings`, none with a default, names every one that is missing before doing anything, and exits 0 when every item passed, 1 otherwise. Make also reads `.env`, or the file `ENV_FILE=<file>` names, a variable of the environment replacing the one of the file.

## Inside the package

```mermaid
flowchart LR
    definitions["definitions<br/>read and validate a file"] --> model["model<br/>resolve pins, merge"]
    model --> assessment["assessment<br/>check a DMP"]
    model --> packages["packages<br/>KM and template"]
    packages --> dsw["dsw<br/>a running instance"]
    definitions --> store["store<br/>DMP database"]
    assessment --> api["api<br/>the DMP API"]
    store --> api
    cli["cli"] -.-> definitions & model & assessment & packages & store & api & dsw
```

| Package | Knows | Depends on |
|---|---|---|
| `definitions` | where a definition lives, how it is read and checked, what changed since a git revision | jsonschema, pyyaml |
| `model` | which rules files a pin names, and how they merge | `definitions` |
| `assessment` | whether a DMP holds up against a model | `model` |
| `packages` | what a field becomes in DS Wizard, the two packages | `model`, jinja2 |
| `store` | the DMP database: its schema, the definitions in it, the DMPs | psycopg |
| `api` | the routes, the tokens, what each write checks | `assessment`, `store`, FastAPI |
| `dsw` | a running instance: its administrator, its packages, its submission service | `packages`, the standard library |
| `cli` | the command line, one module per group | everything above |

The rule that keeps the layout stable is what a module **knows**, not who calls it: `dsw` speaks HTTP to DS Wizard and knows nothing of the database, `store` knows SQL and nothing of DS Wizard. The base install needs only jsonschema, pyyaml and jinja2; the `store` extra adds psycopg, the `api` extra FastAPI and uvicorn on top of it.

## The image

One image, `madmp`, built from the repository's `Dockerfile`, runs both halves of the stack's own code:

- `madmp store migrate` and `madmp store sync`, once before the API starts (`dmp-postgres-prepare`)
- `madmp api serve`, its default command
- `madmp dsw admin`, `madmp dsw publish` and `madmp dsw submission`, at each start or deployment, once DS Wizard and the API are ready (`dsw-server-prepare`)

It carries the definitions it was built with, so the database holds exactly the rules and projects of the image's commit, and DS Wizard their packages. See [The image](../deployment/index.md#the-madmp-image).
