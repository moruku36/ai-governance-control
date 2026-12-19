# AI Governance Control

**English** · [日本語](README.ja.md)  |  [Local demo](#try-the-local-demo) · [Safety model](#safety-model) · [Documentation](docs/README.md)

**Experimental** · Python 3.11+ · `MANUAL_ONLY` · [MIT](LICENSE)

A passing test tells you which checks ran. Should the change go into `main`? AI Governance Control helps maintainers review edits from people, Codex and Claude Code. A task defines the scope, a verifier checks the candidate on the isolated path, and a human decides whether to merge.

## How work reaches review

![Two paths. The local demo stops at a check summary. An approved offline Linux job separates artifact collection from independent verification. A passing candidate still needs PR checks and human review.](docs/diagrams/architecture.en.svg)

[Mermaid source](docs/diagrams/architecture.en.mmd) · [Architecture](docs/architecture/ARCHITECTURE.md) · [Supported environments](docs/compatibility/matrix.md)

| If you want to… | Start here |
| --- | --- |
| Check an existing, trusted edit without running an AI agent | [Run the local demo](#try-the-local-demo) |
| Run a registered command offline with approval | [Linux container setup and recovery](docs/operations/APPROVED_CONTAINER_LOOP.md) |
| Assess support for external tools and delegated tasks | [Proposed agent workflows](docs/agent-workflows/README.md) · [Current implementation](docs/operations/PROJECT_STATE.md) |

## Try the local demo

> [!IMPORTANT]
> Use **trusted code only**. The demo runs commands directly on your machine. It checks the task file’s format but does not enforce `allowed_paths` or `prohibited_paths`.

From the repository root, activate a Python 3.11+ virtual environment. Install the development dependencies and check the environment.

```bash
python -m pip install -e ".[dev]"
python -m orchestrator.cli doctor
```

If the summary says `environment OK` and `MANUAL_ONLY`, **exit code 2 is expected**. Run the demo separately so this status does not interrupt the next step.

```bash
python -m orchestrator.cli demo --task-file tasks/templates/basic-task.yaml --worktree .
```

The [sample task](tasks/templates/basic-task.yaml) runs `pytest` against the current checkout. A successful run prints `=== Result: SUCCESS ===`. This confirms the local checks passed. It provides no signed evidence or merge approval.

[Use your own repository](docs/getting-started.md) · [Require an output file](tasks/templates/example-artifact-task.yaml)

## Safety model

| Stage | What it establishes |
| --- | --- |
| **Execution** | A registered job runs in an offline container on a Linux host with local Docker. The controller manages the policy, ledger and approvals. |
| **Collection** | `COLLECTED` means the artifacts arrived. The independent verifier still needs to check the candidate against the worktree. |
| **Verification** | The current handoff refuses tasks that require proof of a complete diff. The adapter does not create a candidate commit. |
| **Human review** | High-impact operations require human approval. A human reviews the PR and decides whether to merge. The project does not deploy automatically. |

## Repository map

| Area | Files and guides |
| --- | --- |
| Define a task | [Templates](tasks/) · [Schemas](schemas/) · [Execution profiles](config/) |
| Follow a run | [Control logic](orchestrator/core/) · [Adapter code](orchestrator/adapters/) · [Adapter guide](docs/adapters/README.md) |
| Check the implementation | [Tests](tests/) · [CI scripts](scripts/) · [Architecture](docs/architecture/) |
| Explore the design | [Agent workflows](docs/agent-workflows/) · [Operations](docs/operations/) · [Trust boundaries](docs/security/) · [Research](docs/research/) |

[Documentation index](docs/README.md) · [Contributing](CONTRIBUTING.md) · [Security](SECURITY.md) · [Project history](docs/operations/repository-url-migration.md)
