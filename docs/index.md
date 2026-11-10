---
title: Home
hide:
  - navigation
  - toc
---

<div class="hero" markdown>

<div class="dive">
<svg viewBox="0 0 1200 220" preserveAspectRatio="xMidYMax slice" aria-hidden="true">
  <path class="surface" d="M0 42 q 25 -8 50 0 t 50 0 t 50 0 t 50 0 t 50 0 t 50 0 t 50 0 t 50 0 t 50 0 t 50 0 t 50 0 t 50 0 t 50 0 t 50 0 t 50 0 t 50 0 t 50 0 t 50 0 t 50 0 t 50 0 t 50 0 t 50 0 t 50 0 t 50 0"/>
  <path class="depth" d="M0 95 H1200 M0 148 H1200 M0 201 H1200"/>
  <path class="track" d="M0 42 L150 188 L300 42 L450 188 L600 42 L750 188 L900 42 L985 125"/>
  <g class="stage">
    <circle cx="300" cy="42" r="7"/><text x="300" y="22">planned</text>
    <circle cx="600" cy="42" r="7"/><text x="600" y="22">collected</text>
    <circle cx="900" cy="42" r="7"/><text x="900" y="22">published</text>
  </g>
  <g class="glider" transform="translate(1025 164) rotate(44)">
    <path class="antenna" d="M-32 0 H-56"/>
    <path d="M-26 -3 L-40 -17 L-34 -17 L-16 -5 Z"/>
    <path d="M-2 3 L-24 20 L-17 20 L12 4 Z"/>
    <rect x="-35" y="-7" width="70" height="14" rx="7"/>
  </g>
</svg>
</div>

<span class="kicker">SOCIB, the ENVRI/JERICO thematic pilot of OSTrails</span>

# Rules-driven maDMPs

> A rule added to a JSON file becomes a DS Wizard question **and** a check of every DMP submitted, with no code and no room for drift.

Machine-actionable Data Management Plans, from one declarative rule set: the RDA DMP Common Standard, with the OSTrails Application Profile on top of it. It generates the questionnaire of the Data Stewardship Wizard, the template that turns its answers into a maDMP, and the assessment each maDMP faces before it is stored.

[Get started](getting-started.md){ .md-button .md-button--primary } [Read the case](case/context.md){ .md-button } [Source code](https://github.com/pstcricq/ostrails-madmp){ .md-button }

</div>

*A glider sends its data each time it surfaces. A DMP can be submitted again as its data is planned, collected, then published, and each accepted version is kept.*

This site is both the case study SOCIB contributed to OSTrails deliverable **D4.3, Case Studies and Proof of Concept Instances** (see [D4.3](project/d4-3.md)), and the technical guide of the `madmp` repository that implements it. To install and run the project quickly, the [README](https://github.com/pstcricq/ostrails-madmp#readme) is the shorter path.

## From a rule to a stored DMP

<div class="waypoints">
<a href="guide/rules/"><strong>Declare</strong><span>the rules of each standard, versioned, and the project that pins them</span></a>
<a href="guide/knowledge-model/"><strong>Generate</strong><span>the questionnaire and the document template, from the same fields</span></a>
<a href="guide/dsw/"><strong>Fill in</strong><span>a researcher answers in DS Wizard, then submits the document</span></a>
<a href="guide/assessment/"><strong>Assess</strong><span>every maDMP, against the rules it names</span></a>
<a href="guide/database/"><strong>Store</strong><span>each accepted version, never overwritten, read through the API</span></a>
</div>

**Status: tested end to end, deployed by CD.** A researcher fills in the generated questionnaire, clicks Submit, and the maDMP is assessed against the rules it names and stored as the next version of its project's DMP. The chain runs on a laptop under Docker Compose, on a local Kubernetes cluster, and on a remote Kubernetes cluster deployed by the GitLab CD. It has not yet carried a real project of a research group in production.

## By the numbers

Measured on the glider project 1.0.0, DS Wizard 4.31.

<div class="readings">
  <a class="reading" href="guide/rules/"><span class="label">Rules loaded</span><span class="figure">146 + 21 fields</span><span class="note">The RDA DMP Common Standard as the base, the OSTrails profile adding 17 fields of its own.</span></a>
  <a class="reading" href="guide/knowledge-model/"><span class="label">Generated questionnaire</span><span class="figure">171 questions</span><span class="note">492 events in 9 chapters, 81 of the questions required.</span></a>
  <a class="reading" href="guide/document-template/"><span class="label">Generated template</span><span class="figure">83 950 characters</span><span class="note">Of Jinja that renders the answers into a maDMP JSON document.</span></a>
  <a class="reading" href="guide/assessment/"><span class="label">Assessment</span><span class="figure">every write</span><span class="note">Presence, shape, type, vocabularies and unexpected keys, each message naming the standard that imposes it.</span></a>
  <a class="reading" href="guide/database/"><span class="label">DMP database</span><span class="figure">never overwritten</span><span class="note">Every version kept with its assessment and the project version it came from; PostgreSQL refuses an update.</span></a>
  <a class="reading" href="development/"><span class="label">Tests</span><span class="figure">661</span><span class="note">561 unit tests, 95 integration tests against a real PostgreSQL, the API and the image, 5 smoke tests on a running stack.</span></a>
</div>

## How it fits together

```mermaid
flowchart LR
    rules["<b>Rules</b><br/>RDA DCS, OSTrails profile"]
    projects["<b>Projects</b><br/>pin rules versions"]
    model["<b>Model</b><br/>pinned rules, merged"]
    km["<b>Knowledge Model</b><br/>the questionnaire"]
    template["<b>Document template</b><br/>answers to maDMP JSON"]
    dsw["<b>DS Wizard</b><br/>a researcher writes the DMP"]
    api["<b>DMP API</b><br/>assesses, stores"]
    db[("<b>DMP database</b>")]

    rules --> model
    projects --> model
    model --> km
    model --> template
    km --> dsw
    template --> dsw
    dsw -- "Submit" --> api
    api --> db
```

The rules and the projects are data in the repository. `madmp` builds the two packages from them and publishes both to DS Wizard, and they agree because they are derived from the same field paths. See [Architecture](guide/architecture.md).

## Where to go next

<div class="grid cards" markdown>

-   :material-lightbulb-on-outline:{ .lg .act } __Why this exists__

    The problem three hand-built artifacts create, and the principle that removes it.

    [:octicons-arrow-right-24: The problem](case/problem.md)

-   :material-rocket-launch-outline:{ .lg .act } __Run it__

    Install, validate the definitions, build the packages, start the stack.

    [:octicons-arrow-right-24: Getting started](getting-started.md)

-   :material-book-open-variant:{ .lg .sea } __Understand a part__

    Rules, projects, the assessment, the two packages, the database, the API, DS Wizard.

    [:octicons-arrow-right-24: Guide](guide/architecture.md)

-   :material-kubernetes:{ .lg .sea } __Deploy it__

    The values, Docker Compose, Kubernetes, and the CI and CD on GitHub and GitLab.

    [:octicons-arrow-right-24: Deployment](deployment/index.md)

-   :material-code-braces:{ .lg .act } __Look up the code__

    The commands, the settings and the modules of the `madmp` package.

    [:octicons-arrow-right-24: Code reference](reference/index.md)

-   :material-map-marker-path:{ .lg .act } __See where it stands__

    The D4.3 case study, the lessons, the known limits and what is next.

    [:octicons-arrow-right-24: Project](project/d4-3.md)

</div>

## Author

<div class="grid cards" markdown>

-   :material-account-outline:{ .lg .sea } __Pierre St-Cricq dit Lompre__

    Designed and developed the rules, the generators, the assessment, the DMP API and their deployment, at SOCIB, for the ENVRI/JERICO thematic pilot of OSTrails.

    [:fontawesome-brands-github: pstcricq](https://github.com/pstcricq) · [:material-email-outline: pstcricq@socib.es](mailto:pstcricq@socib.es)

-   :material-domain:{ .lg .sea } __SOCIB__

    Balearic Islands Coastal Observing and Forecasting System, Palma. With Miguel Charcos Llorens and Oana Dragomir.

    [:material-web: www.socib.es](https://www.socib.es) · [:material-earth: ostrails.eu](https://ostrails.eu)

</div>

---

OSTrails is funded by the European Union under HORIZON-INFRA-2023-EOSC-01, grant agreement 101130187. Views and opinions expressed are those of the authors only and do not necessarily reflect those of the European Union or the European Research Executive Agency.
