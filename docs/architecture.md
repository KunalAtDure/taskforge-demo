# TaskForge architecture

TaskForge is a control plane (FastAPI + React) that runs a governed, six-agent workflow against a separate
target application (`demo-app/`, the WorkBoard). GitHub Issues are the source of work; a pull request that
waits for a human is the only output.

## System architecture

```mermaid
flowchart TB
    subgraph GH["GitHub"]
        I["Issues + labels<br/>(source of truth)"]
        PR["Pull requests"]
        CI["GitHub Actions<br/>scope-guard · workboard-checks · acceptance"]
        BP["Branch protection<br/>checks + 1 human approval"]
    end

    subgraph CP["TaskForge control plane (this repo: backend/ + frontend/)"]
        UI["React UI<br/>Factory Control Center"]
        API["FastAPI<br/>REST + Server-Sent Events"]
        ORCH["Orchestrator<br/>explicit state machine"]
        RT["Agent runtime<br/>budget · cancellation · audit"]
        LLM["LiteLLM router<br/>one model per agent"]
        DB[("SQLite<br/>runs · executions · events · tool calls")]
    end

    subgraph WS["Isolated workspace per run"]
        WT["git worktree + branch factory/issue-N-run-R"]
        TOOLS["Restricted tools<br/>read · search · write · replace<br/>run tests / typecheck / lint"]
        APP["demo-app/ only<br/>acceptance/ and configs read-only"]
    end

    subgraph M["Model providers"]
        OL["Ollama Cloud (demo)<br/>or local Ollama"]
        CL["Anthropic · OpenAI · Gemini<br/>(optional)"]
    end

    UI <-->|SSE + REST| API --> ORCH --> RT --> LLM --> OL & CL
    ORCH --> DB
    RT --> TOOLS --> WT --> APP
    ORCH -->|read issue, labels, comments| I
    ORCH -->|push branch, open PR| PR
    PR --> CI --> BP
```

## Workflow and state machine

```mermaid
stateDiagram-v2
    [*] --> queued
    queued --> preparing: issue open + factory:ready
    preparing --> analysing: worktree + branch created
    analysing --> planning: RequirementSummary (ready)
    analysing --> requires_human: not ready / ambiguous
    planning --> implementing: ImplementationPlan
    implementing --> verifying: DeveloperResult + changes
    state verifying {
        [*] --> QA
        [*] --> Security
        QA: QA (runs unit, acceptance, typecheck, lint)
        Security: Security (deterministic scan + advisory review)
    }
    verifying --> releasing: all checks pass, no blocking finding
    verifying --> fixing: gate failed and attempts remain
    fixing --> implementing: findings returned to Developer
    verifying --> requires_human: attempt limit reached
    releasing --> pr_created: commit, push, PR "Closes #N"
    pr_created --> [*]: human reviews and merges (outside the factory)
    note right of requires_human: also on timeout, token budget,\nmodel failure, cancellation (cancelled)
```

## Agents

| Agent | Input | Output (Pydantic) | Tools | Gates the PR? |
| --- | --- | --- | --- | --- |
| Product Analyst | Issue (untrusted, fenced) | `RequirementSummary` incl. `ready_for_automation` | none | Stops the run if not ready |
| Solution Architect | Requirement + file tree | `ImplementationPlan` | read_file, list_files, search_code | No |
| Developer | Requirement + plan (+ findings on a fix round) | `DeveloperResult` | read, search, write_file, replace_in_file, run_tests, run_acceptance, run_typecheck, run_linter, git_status, git_diff | No |
| QA Engineer | Criteria + real command results + diff | `QAReport` | runs the four checks (recorded as tool calls) | The **checks** do; the LLM report is advisory |
| Security Reviewer | Criteria + scan results + diff | `SecurityReview` | deterministic scan | The **scan** does (secrets, scope, protected paths, unsafe APIs, focused/skipped tests); the LLM review is advisory |
| Release Manager | Verified evidence only | `ReleaseNotes` | none; the orchestrator commits, pushes and opens the PR | No |

The orchestrator, not the agents, owns state and handoffs. Each agent receives the previous agents'
validated outputs from the persisted run context. QA and Security run concurrently with `asyncio.gather`;
both are read-only on the worktree.

## Data model (SQLite)

| Table | Purpose |
| --- | --- |
| `agent_configs` | Agent name, role, provider, model, enabled, temperature (seeded from `agents.yaml`) |
| `runs` | One factory run: issue, mode, state, branch, PR, fix attempts, tokens, cost, persisted `context` (all agent outputs, verification results, diff) |
| `agent_executions` | One agent attempt: configured model, **models reported by the provider**, input, output, error, tokens, cost, timings, `simulated` flag |
| `tool_calls` | Every tool and command call: arguments, ok/failed, result summary, duration |
| `events` | The timeline: every state change, handoff, check, model call, git and GitHub action |

## API

| Method and path | Purpose |
| --- | --- |
| `GET /api/readiness` | GitHub, repo, workspace, providers, per-agent model availability, limits |
| `GET /api/overview` | Board metrics + factory statistics + recent events |
| `GET /api/board` · `GET/PATCH /api/board/tasks/{n}` · `POST /api/board/tasks` | WorkBoard over GitHub issues (create, edit, move, activity) |
| `GET /api/github/issues` · `POST /api/github/seed` | Factory candidates; seed demo labels and issues |
| `GET /api/agents` · `PUT /api/agents/{id}` | Registry: model assignment, enable/disable, stats, instructions |
| `POST /api/runs` · `GET /api/runs` · `GET /api/runs/{id}` · `POST /api/runs/{id}/cancel` | Start, list, inspect, cancel runs |
| `GET /api/stream[?run_id=]` | Server-Sent Events of persisted events |

## Security boundaries

| Boundary | Enforcement |
| --- | --- |
| Agents touch only the target app | `Workspace.resolve`: paths resolved inside `<worktree>/demo-app`; absolute paths, `..` and symlink escapes refused |
| Verification policy is not editable by agents | `acceptance/`, `package*.json`, `tsconfig.json`, `vite.config.ts`, `eslint.config.js`, `AGENTS.md` are read-only in the workspace; CI `scope-guard` (rules read from the base branch) fails any factory PR that touches them or anything outside `demo-app/`; the GitHub App has no Workflows permission |
| No arbitrary commands | Four fixed argv vectors (`npm test`, `vitest run acceptance/<file>`, `npm run typecheck`, `npm run lint`), no shell, timeout, output truncated |
| No secrets in the workspace | Commands run with `PATH`, `HOME`, `CI` only; tokens (GitHub, `OLLAMA_API_KEY`, provider keys) never reach agents or the browser. The Ollama key goes only to `OLLAMA_API_BASE`, as a Bearer header, from the backend |
| Untrusted issue text | Wrapped in `<untrusted_issue>` with explicit instructions; only `factory:ready` issues run; issue text cannot add tools or permissions |
| Main is never modified | Worktree + `factory/*` branch; the orchestrator commits only `demo-app/` |
| Agents cannot approve or merge | No code path exists; branch protection requires the checks and a human approval; the GitHub App identity differs from the reviewer's |
| Bounded execution | Fix-attempt limit, run timeout, per-run token budget, developer/architect step limits, cancellation, escalation to `requires_human` with an issue comment |
| Honest reporting | No model fallback; the model reported by the provider is recorded per execution; simulation mode is flagged on every event and execution |

## Model providers

Each agent is assigned one provider and model in the registry (seeded from `AGENTS_CONFIG_PATH`). Ollama is
reached at `OLLAMA_API_BASE`: a local server, or Ollama Cloud (`https://ollama.com`) with `OLLAMA_API_KEY`.
Readiness lists the models the server offers (`/api/tags`) and refuses a run if any assigned model is missing.

| Set | File | Used for |
| --- | --- | --- |
| Ollama Cloud | `backend/agents.cloud.yaml` | The demo: six models from six families; strongest on the Developer, cheap on the advisory reviews |
| Local default | `backend/agents.yaml` | 32 GB machines or a GPU; about 35 GB of models |
| Local light | `backend/agents.light.yaml` | 16 GB machines; all 8B or smaller |

`backend/scripts/bakeoff.py` compares models on the real task: the real orchestrator, models, worktree and
checks, with GitHub faked and every run in a temporary repository.

## Known risks

- **Model quality.** Small local models (7B to 14B) can stall in tool loops or ignore exact UI text; cloud models
  are larger but still not guaranteed. Mitigations: clear acceptance criteria with exact strings, human-written
  acceptance tests, the bounded fix loop, the bake-off, and rehearsing with the exact models used on stage.
- **Network dependence (cloud).** With Ollama Cloud every agent call needs internet and depends on Ollama's
  service, plan credit and rate limits (3 concurrent requests on Pay as you go and Pro; QA and Security use 2).
  Fallbacks: simulation mode (clearly labelled) and the recording.
- **Model retirement (cloud).** Ollama retires cloud models; readiness shows them unavailable and the run refuses to
  start rather than substituting another model.
- **Latency.** A full run takes minutes. Start the run early in the talk (see the runbook).
- **One run at a time.** The POC refuses a second concurrent run by design.
