# TaskForge: the Agentic Software Factory

**One GitHub issue → six specialised agents → six different models → coordinated execution →
independent verification → a verified pull request → human approval.**

TaskForge is a working proof of concept. It is not a chatbot and not an animation: agents make real edits in an
isolated git worktree, real tests decide, and a real pull request waits for a human.

| Part | What it is |
| --- | --- |
| `demo-app/` | **WorkBoard**, the small React app the agents modify. It has search; the demo issue adds priority filtering. |
| `backend/` | FastAPI control plane: orchestrator, six agents, LiteLLM routing, restricted workspace, GitHub integration, SQLite. |
| `frontend/` | React UI: Overview, WorkBoard, **Factory Control Center**, Agent Registry, Execution History, GitHub Integration, Settings. |
| `.github/workflows/` | Independent CI for every PR (`scope-guard`, `workboard-checks`, `acceptance`), issue sync on merge, TaskForge's own CI. |
| `docs/` | [Architecture and diagrams](docs/architecture.md) · [Live demo runbook](docs/demo-runbook.md) |

## The six agents

| Agent | Default model (Ollama) | Responsibility | Output |
| --- | --- | --- | --- |
| Product Analyst | `llama3.1:8b` | Turns the issue into testable criteria; judges readiness | `RequirementSummary` |
| Solution Architect | `qwen2.5:14b` | Reads the codebase with read-only tools; plans | `ImplementationPlan` |
| Developer | `qwen2.5-coder:14b` | Edits code with restricted tools in a worktree; runs checks | `DeveloperResult` |
| QA Engineer | `mistral-nemo:12b` | Runs unit, acceptance, type and lint checks; maps them to criteria | `QAReport` |
| Security Reviewer | `gemma3:12b` | Deterministic scan + advisory review of the diff | `SecurityReview` |
| Release Manager | `llama3.2:3b` | Writes the PR from verified evidence | `ReleaseNotes` |

Change any assignment in the Agent Registry (Ollama, Anthropic, OpenAI or Gemini). A missing model is shown as
unavailable and the run refuses to start: there is no silent fallback. The model reported by the provider
is recorded for every execution.

## Quick start

Requirements: git, Node.js 22, Python 3.12, [Ollama](https://ollama.com), a GitHub repository you control.

```sh
scripts/setup.sh            # installs everything, runs WorkBoard's checks, pulls the models
                            # (--light pulls a smaller set for 16 GB machines)
# edit .env (created from .env.example): GITHUB_REPO + GitHub App or token
scripts/dev.sh              # backend :8000 + UI :5173
```

Open http://127.0.0.1:5173 → **Settings** shows exactly what is missing.

### GitHub setup (15 minutes)

1. Push this repository to GitHub (private is fine) and set `GITHUB_REPO=owner/name`:
   `git init -b main && git add -A && git commit -m "TaskForge" && gh repo create owner/name --private --source . --push`
2. Create a **GitHub App** (Settings → Developer settings → GitHub Apps → New). Webhook: off.
   Repository permissions: **Contents** read/write, **Issues** read/write, **Pull requests** read/write,
   **Checks** read, Metadata read. **Workflows: no access.** Install it on the repository only.
   Set `GITHUB_APP_ID` and `GITHUB_APP_PRIVATE_KEY_PATH`.
   (A fine-grained token in `GITHUB_TOKEN` also works, but then PRs are authored by you and you cannot approve them.)
3. `scripts/protect-main.sh owner/name`: main requires `scope-guard`, `workboard-checks`, `acceptance` and one approval
   (private repos need GitHub Team or Pro for branch protection).
4. In the UI: **GitHub Integration → Seed demo issues**. On a fresh repository the demo issue is **#7**,
   "Add priority filtering to the WorkBoard task list", labelled `factory:ready`.

### Hardware and timing

The default set needs about 35 GB of disk and runs best with 32 GB of RAM or a GPU; Ollama loads one
model at a time. On a 16 GB laptop use `AGENTS_CONFIG_PATH=backend/agents.light.yaml` (all 8B or smaller), then
delete `backend/.data/taskforge.db` so the registry is re-seeded. Expect a full run to take a few minutes;
the runbook starts it at the beginning of the talk.

## How a run works

1. **Start**: only an open issue with `factory:ready` can start. Labels move to `factory:in-progress`.
2. **Workspace**: a git worktree on `factory/issue-N-run-R`. `node_modules` is shared read-only; agents cannot install packages.
3. **Analyst → Architect → Developer**: each receives the previous agent's validated JSON from the persisted run context.
4. **Verification**: QA and Security run **in parallel**. Mandatory gate: unit tests, the human-written acceptance tests named in the issue, type check, lint, and the deterministic scan.
5. **Fix loop**: if the gate fails, failing output and findings go back to the Developer. At most `MAX_FIX_ATTEMPTS` rounds, then the run stops for a human, labels `factory:failed`, and comments on the issue. **No PR.**
6. **Release**: the Release Manager writes the PR text; the orchestrator commits only `demo-app/`, pushes, opens the PR with `Closes #N`, and comments a summary on the issue.
7. **Human**: CI runs again independently; a human reviews and merges. The `factory-issue-sync` workflow then marks the issue Completed.

Limits: run timeout, per-run token budget, step limits, cancellation, one run at a time.

## Modes

- **Live** (`TASKFORGE_MODE=live`): real model calls, repository operations and GitHub writes.
- **Simulation** (`TASKFORGE_MODE=simulation`): a deterministic replay for when Ollama or the network is
  unavailable. Every screen shows a SIMULATION banner, every event and execution is flagged, no model is called
  and nothing is written to GitHub.

## Tests

```sh
cd backend && .venv/bin/python -m pytest -q     # 46 tests
cd demo-app && npm test && npm run typecheck && npm run lint
cd frontend && npm run build
```

The backend suite includes a full end-to-end run with real git worktrees, real npm, vitest, tsc and eslint, a
real failed acceptance test fixed on attempt 2, and a push to a local remote; only the model replies are
scripted and GitHub is faked. Other tests cover the attempt limit (no PR), refused protected-path writes,
analyst escalation, model failures reported rather than swapped, cancellation, simulation labelling, the
GitHub App token flow, label policy, the workspace sandbox and the real LiteLLM → Ollama request path against a
local fake Ollama server.

## Troubleshooting

| Symptom | Fix |
| --- | --- |
| Agent shows "model unavailable" | `ollama pull <model>`, or change the model in the Agent Registry |
| "Ollama not reachable" | `ollama serve`; check `OLLAMA_API_BASE` |
| Run refuses to start: "not eligible" | Add the `factory:ready` label to the issue |
| Run refuses: "npm ci in demo-app/ first" | `cd demo-app && npm ci` |
| Developer stops with "step limit" | Use a stronger coding model for the Developer, or raise `DEVELOPER_MAX_STEPS` |
| CI does not run on the factory PR | The push must use the GitHub App or a PAT, not `GITHUB_TOKEN` (already the case here) |
| Runs marked "Interrupted by a server restart" | Expected: runs cannot resume after a restart; start a new one |
