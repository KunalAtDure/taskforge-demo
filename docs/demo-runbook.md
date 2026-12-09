# Live demo runbook: What The AI?, 11 December 2026

The demo shows one GitHub issue going through six agents on six models from six different families
(served by Ollama Cloud), failing verification once, being corrected, and ending as a pull request that
waits for a human.

**Models run in the cloud, so the live run needs internet.** The stage laptop runs macOS 13, which current
Ollama builds do not support, so the models are not local. Plan the network (below) as carefully as the slides.

## Before the day

| When | Task | Done when |
| --- | --- | --- |
| Tue 8 Dec ✅ | Push this repo to GitHub, create the GitHub App, fill `.env`, `scripts/setup.sh`, `scripts/protect-main.sh owner/repo` | Settings page shows every check green |
| Tue 8 Dec ✅ | Ollama Cloud key in `.env` with `AGENTS_CONFIG_PATH=backend/agents.cloud.yaml` | Settings shows "Ollama Cloud" and six agents ready |
| Tue 8 Dec ✅ | GitHub Integration → **Seed demo issues** | Priority filter issue is #7 |
| Tue 8 Dec ✅ | Model bake-off (`backend/scripts/bakeoff.py`: real models, no GitHub writes) | 6 of 6 runs passed on attempt 1 (Developer `kimi-k2.7-code` and `minimax-m3`, 3 each) |
| Tue 8 Dec ✅ | End-to-end check: task #9 created in the UI, factory run → PR #10, human merge | #9 Completed; WorkBoard then shows **5 Completed**, 2 In Progress, 2 To Do |
| Wed 9 Dec ✅ | Run the factory on #7 three times on the stage laptop; `scripts/reset-demo.sh 7` between runs | 3 of 3 reached "PR awaiting human review" with required checks green: PR #12 (2m25s, 119k tokens), #14 (2m31s, 192k), #15 (3m31s, 475k) |
| Wed 9 Dec ✅ | Raise `RUN_TOKEN_BUDGET` from 600k to 1.5M in `.env`, restart the backend | Run #4's Developer alone used 475k tokens, so a fix round would have hit 600k; readiness shows 1500000 |
| Wed 9 Dec | If runs are slow or unreliable: switch the Developer to another model in the Agent Registry (bake-off results) | Go/no-go for a live run decided |
| Wed 9 Dec | Ollama account: confirm the plan and that the credit covers about 20 runs; note the 3 concurrent requests on Pay as you go and Pro | Usage page checked |
| Thu 10 Dec | Record one complete successful run (screen recording, 2x later) | Fallback video plays offline |
| Wed 9 Dec ✅ | Keep one finished rehearsal PR: run, wait for CI, **close it without merging**, then reset | PR #15 closed without merging; its commit is kept on `backup/issue-7-run-4` |
| Thu 10 Dec | Ask the venue for wired or dedicated Wi-Fi; set up a phone hotspot as backup and test a run on it | One run completed on the hotspot |
| Fri 11 Dec, morning | `scripts/reset-demo.sh 7`; start TaskForge; open the tabs; check the venue network | #7 in To Do with `factory:ready`; Settings all green on the venue network |

**Start TaskForge** on the stage laptop (ports 8000/5173 are used by other projects there):
`nvm use 20.19.5 && TASKFORGE_API_PORT=8765 TASKFORGE_UI_PORT=5180 scripts/dev.sh`, then open http://127.0.0.1:5180.

**No warming needed.** Cloud models are already loaded; the first call is as fast as the rest. Settings →
readiness checks the key and that every assigned model is still offered (Ollama retires cloud models).

## On stage (fits the 10-minute talk)

A full run takes several minutes (the test and lint runs and the Developer's tool loop dominate). Start it
during the cover slide so it works while you present, then come back to it.

| Time | Slide | On screen | Say |
| --- | --- | --- | --- |
| 0:00 | 1 Cover | **WorkBoard**: completed, in progress, backlog | "This is a real team board, backed by GitHub issues." |
| 0:15 | 1 Cover | **Factory Control Center** → select #7 → **Start Factory** | "I've just handed this issue to six agents. Let's see where they are in a few minutes." |
| 0:20–2:35 | 2–5 | Slides | Concept, layers, context |
| 2:35 | 6 Demo | Factory Control Center | Point at the six cards: six roles, six models, the orchestrator owning state |
| 2:55 | 6 Demo | Click **Developer** → detail panel: tool calls, model reported by the provider | "Real edits, only through allow-listed tools, in an isolated worktree." |
| 3:30 | 6 Demo | **Tests** tab → verification history | Passed first time (likely): "QA ran the human-written acceptance tests, type check and lint: real commands, real results, all green on attempt 1." If attempt 1 failed: "one failed; the finding went back to the Developer: attempt 2 of 3." |
| 4:15 | 6 Demo | **Diff** tab, then **Pull request** tab | "Evidence, not claims: every check is a real command result." |
| 4:45 | 6 Demo | Open the PR on GitHub: CI checks, `Closes #7`, run record | "CI runs again, independently. Branch protection needs a human approval." |
| 5:20 | 7–13 | Slides | Trust, governance, adoption |
| 9:40 | 14 Close | Back to the run: **PR awaiting human review** | "It worked the whole time I was talking. The factory cannot merge. A human still decides." |

If the run is still going at 2:35, narrate the live pipeline and timeline, show the rehearsal PR for the
end state, and return to the live run at 9:40.

## What the audience should see

- Six cards with six models from six families (Ollama Cloud · gpt-oss:120b, minimax-m3, kimi-k2.7-code, glm-5.3-flash, gemma4:31b, deepseek-v4.1-flash), each with "✓ called" once the provider has answered. If asked why these: the strongest model on the Developer, whose work decides the run; cheap ones where the review is advisory and real checks decide.
- Analyst → Architect → Developer, then QA and Security **running at the same time**.
- Most likely a green attempt 1: with the cloud models every rehearsal so far passed first time (0 fix rounds in 7 runs). Say so: "the checks decided, not the agents". If attempt 1 does fail (typically the exact empty-state text or the checkbox group), point at the "fix loop" label and the green attempt 2.
- A branch `factory/issue-7-run-N`, a PR with `Closes #7`, a run record table, and the issue labelled `factory:review`, still open.

A run that fails is still a good demo of governance: the run stops at the attempt limit, labels the issue
`factory:failed`, comments "needs a human", and **does not open a PR**. Say so, then show the rehearsal PR.

## Fallbacks

| Problem | What to do |
| --- | --- |
| Run slower than the talk | Show the rehearsal PR; return to the live run at the end |
| Agent fails or hits the limit | Present escalation as the control working; show the rehearsal PR |
| Venue network fails before the talk | Switch to the phone hotspot; check Settings is green |
| No network at all | Set `TASKFORGE_MODE=simulation`, restart the backend, and **say it is a simulation**: the UI shows a SIMULATION banner on every screen and event. Or play the recording at 2x |
| Ollama Cloud outage or slow responses | Recording at 2x and narrate |
| Settings: a model "not offered by Ollama Cloud" | It was retired: pick another in the Agent Registry (bake-off list) before starting |
| Settings: "HTTP 401: check OLLAMA_API_KEY" | Key missing, mistyped or revoked: fix `.env` and restart the backend; otherwise recording |
| Agents fail with another HTTP error (for example 402 or 429) | Likely credit or rate limits: check the usage page on ollama.com; otherwise recording |
| GitHub rate limit or outage | Recording |

## Reset between rehearsals

```sh
scripts/reset-demo.sh 7
```

Closes open factory PRs (not merged ones), deletes `factory/*` branches, reopens #7, restores
`factory:ready` and `status:todo`. Runs stay in Execution History.

To keep a rehearsal PR's code, copy its commit to a branch outside `factory/*` before or after the reset
(the backup PR #15 lives on `backup/issue-7-run-4`). A closed PR's diff and checks stay viewable even
without its branch, but it can't be reopened.
