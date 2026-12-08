# Live demo runbook: What The AI?, 11 December 2026

The demo shows one GitHub issue going through six agents on six different local models, failing
verification once, being corrected, and ending as a pull request that waits for a human.

## Before the day

| When | Task | Done when |
| --- | --- | --- |
| Tue 8 Dec | Push this repo to GitHub, create the GitHub App, fill `.env`, `scripts/setup.sh`, `scripts/protect-main.sh owner/repo` | Settings page shows every check green |
| Tue 8 Dec | GitHub Integration → **Seed demo issues** | WorkBoard shows 4 Completed, 2 In Progress, 2 To Do; the priority filter issue is #7 on a fresh repo |
| Wed 9 Dec | Run the factory on #7 three times on the stage laptop; `scripts/reset-demo.sh 7` between runs | 2 of 3 runs reach "PR awaiting human review"; note the duration |
| Wed 9 Dec | If runs are slow or unreliable: switch the Developer to a stronger model in the Agent Registry, or use `agents.light.yaml` for speed | Go/no-go for a live run decided |
| Thu 10 Dec | Record one complete successful run (screen recording, 2x later) | Fallback video plays offline |
| Thu 10 Dec | Keep one finished rehearsal PR: run, wait for CI, **close it without merging**, then reset | A closed PR with diff, checks and run record to show as "last night's run" |
| Fri 11 Dec, morning | `scripts/reset-demo.sh 7`; `ollama ps`; warm the models (see below); open the tabs | #7 in To Do with `factory:ready`; Settings all green |

**Warm the models** so the first call does not pay the load time: `for m in llama3.1:8b qwen2.5:14b qwen2.5-coder:14b mistral-nemo:12b gemma3:12b llama3.2:3b; do ollama run $m "ok" >/dev/null; done`.
Set `OLLAMA_KEEP_ALIVE=1h` in the Ollama environment so they stay loaded.

## On stage (fits the 10-minute talk)

A full run on local 14B models takes several minutes. Start it during the cover slide so it works while
you present, then come back to it.

| Time | Slide | On screen | Say |
| --- | --- | --- | --- |
| 0:00 | 1 Cover | **WorkBoard**: completed, in progress, backlog | "This is a real team board, backed by GitHub issues." |
| 0:15 | 1 Cover | **Factory Control Center** → select #7 → **Start Factory** | "I've just handed this issue to six agents. Let's see where they are in a few minutes." |
| 0:20–2:35 | 2–5 | Slides | Concept, layers, context |
| 2:35 | 6 Demo | Factory Control Center | Point at the six cards: six roles, six models, the orchestrator owning state |
| 2:55 | 6 Demo | Click **Developer** → detail panel: tool calls, model reported by the provider | "Real edits, only through allow-listed tools, in an isolated worktree." |
| 3:30 | 6 Demo | **Tests** tab → verification history | If attempt 1 failed: "QA ran the human-written acceptance tests; one failed; the finding went back to the Developer: attempt 2 of 3." |
| 4:15 | 6 Demo | **Diff** tab, then **Pull request** tab | "Evidence, not claims: every check is a real command result." |
| 4:45 | 6 Demo | Open the PR on GitHub: CI checks, `Closes #7`, run record | "CI runs again, independently. Branch protection needs a human approval." |
| 5:20 | 7–13 | Slides | Trust, governance, adoption |
| 9:40 | 14 Close | Back to the run: **PR awaiting human review** | "It worked the whole time I was talking. The factory cannot merge. A human still decides." |

If the run is still going at 2:35, narrate the live pipeline and timeline, show the rehearsal PR for the
end state, and return to the live run at 9:40.

## What the audience should see

- Six cards with six different models (Ollama · llama3.1:8b, qwen2.5:14b, qwen2.5-coder:14b, mistral-nemo:12b, gemma3:12b, llama3.2:3b), each with "✓ called" once the provider has answered.
- Analyst → Architect → Developer, then QA and Security **running at the same time**.
- Often a real failed check on attempt 1 (typically the exact empty-state text or the checkbox group), the "fix loop" label, and a green attempt 2.
- A branch `factory/issue-7-run-N`, a PR with `Closes #7`, a run record table, and the issue labelled `factory:review`, still open.

A run that fails is still a good demo of governance: the run stops at the attempt limit, labels the issue
`factory:failed`, comments "needs a human", and **does not open a PR**. Say so, then show the rehearsal PR.

## Fallbacks

| Problem | What to do |
| --- | --- |
| Run slower than the talk | Show the rehearsal PR; return to the live run at the end |
| Agent fails or hits the limit | Present escalation as the control working; show the rehearsal PR |
| Ollama crashed or the laptop is struggling | Play the recording at 2x and narrate |
| No network | Set `TASKFORGE_MODE=simulation`, restart the backend, and **say it is a simulation**: the UI shows a SIMULATION banner on every screen and event |
| GitHub rate limit or outage | Recording |

## Reset between rehearsals

```sh
scripts/reset-demo.sh 7
```

Closes open factory PRs (not merged ones), deletes `factory/*` branches, reopens #7, restores
`factory:ready` and `status:todo`. Runs stay in Execution History.
