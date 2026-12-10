# Demo script: TaskForge, 11 December 2026

**The story:** one factory builds two separate products at the same time. Business requests become working software, built by six agents, checked by real tests, and stopped at a human.

| | WorkBoard | Onboarding |
|---|---|---|
| What it is | The team's task app | A three-step registration wizard |
| Repo | `KunalAtDure/taskforge-demo` (`demo-app/`) | `KunalAtDure/onboarding-wizard` (`app/`) |
| Live site | https://kunalatdure.github.io/taskforge-demo/ | https://kunalatdure.github.io/onboarding-wizard/ |
| Built by the factory already | Done badges, due-date indicators | The wizard (#1), the welcome summary (#2) |
| Built on stage | #7 Priority filter | #5 Validate the Account step, then #6 Update the Company step fields |

## Before the talk (T–30 min)

**Terminal 1: reset and start TaskForge**
```sh
cd ~/Projects/taskforge-demo
scripts/reset-demo.sh 7 KunalAtDure/taskforge-demo
scripts/reset-demo.sh 5 KunalAtDure/onboarding-wizard
scripts/reset-demo.sh 6 KunalAtDure/onboarding-wizard
nvm use 20.19.5 && TASKFORGE_API_PORT=8765 TASKFORGE_UI_PORT=5180 scripts/dev.sh
```
`.env` must contain `PROJECTS_CONFIG_PATH=backend/projects.yaml`.

**Terminal 2: WorkBoard as it is today (`main`)**
```sh
cd ~/Projects/taskforge-demo/demo-app && nvm use 20.19.5 && npx vite --port 5174
```

**Terminal 3: WorkBoard preview (loaded with the backup)**
The preview may already exist from a rehearsal: these commands create it only if it is missing, always load the backup, and start the server only if port 5175 is free.
```sh
cd ~/Projects/taskforge-demo && git fetch -q origin
[ -d ~/taskforge-preview ] || { git worktree add --detach ~/taskforge-preview origin/backup/issue-7-run-4 && ln -s "$PWD/demo-app/node_modules" ~/taskforge-preview/demo-app/node_modules; }
cd ~/taskforge-preview && git checkout -q --detach origin/backup/issue-7-run-4
lsof -iTCP:5175 -sTCP:LISTEN >/dev/null && echo "5175 already running" || (cd demo-app && nvm use 20.19.5 && npx vite --port 5175)
```

**Terminal 4: Onboarding preview (loaded with `main`)**
```sh
cd ~/Projects/onboarding-wizard && git fetch -q origin
[ -d ~/onboarding-preview ] || { git worktree add --detach ~/onboarding-preview origin/main && ln -s "$PWD/app/node_modules" ~/onboarding-preview/app/node_modules; }
cd ~/onboarding-preview && git checkout -q --detach origin/main
lsof -iTCP:5177 -sTCP:LISTEN >/dev/null && echo "5177 already running" || (cd app && nvm use 20.19.5 && npx vite --port 5177)
```

**Browser tabs, in this order** (use `localhost` for the apps; `127.0.0.1` won't connect):
1. WorkBoard: http://localhost:5174
2. Onboarding (live site): https://kunalatdure.github.io/onboarding-wizard/
3. TaskForge Board: http://127.0.0.1:5180/board
4. TaskForge Factory: http://127.0.0.1:5180/factory
5. Onboarding preview: http://localhost:5177
6. WorkBoard preview: http://localhost:5175
7. GitHub PRs, one tab per repo

**Go/no-go:**
- Settings says "Ready to run" for **both** applications.
- WorkBoard #7, Onboarding #5 and Onboarding #6 are in To Do with `factory:ready`.
- The phone hotspot is ready.

## On stage

| Time | Do | Say |
|---|---|---|
| **0:00** | **Tab 1, WorkBoard.** Point at the badges and the "Due soon" labels. | "Two products. This is WorkBoard, our task app. The factory built these labels this week; I reviewed and merged them." |
| **0:15** | **Tab 2, Onboarding.** Click Next on an empty form: it goes straight through. Point at **Fax number**. Finish and Submit to show the welcome screen. | "Second product, separate repo, separate deployment. The factory built this whole wizard too, and the welcome screen. But it has gaps: no validation, and who still has a fax?" |
| **0:45** | **Tab 3, Board.** Use the app tabs to show WorkBoard #7, then Onboarding #5 and #6. | "Three requests from two teams, written by humans with acceptance criteria. No developer has touched them." |
| **1:00** | **Tab 4, Factory.** Onboarding tab: pick #5, **Start Factory**. WorkBoard tab: pick #7, **Start Factory**. | "Two products are now being built at once. Separate code, separate repos, no overlap. Back in a few minutes." |
| 1:10–3:30 | Slides 2–5 | Concept, layers, context. |
| **3:30** | **Tab 4.** Switch between the two app tabs. | "Same six agents and the same rules, on two codebases. They share three model calls at a time; extra calls wait their turn instead of failing." |
| **3:50** | Onboarding: click **Developer**, then the **Tests** tab. | "Real edits in an isolated copy. The acceptance tests were written by a human; the factory can't edit them. The checks decide, not the agents." If attempt 1 failed: "The finding went back to the Developer. Attempt 2 of 3." |
| **4:20** | Onboarding #5 PR ready: pick **#6**, **Start Factory**. | "Next request for the same product. One run at a time per product, so it starts now." |
| **4:30** | **Tab 5, Onboarding preview.** Read the branch off #5's run card, then in Terminal 4: `cd ~/onboarding-preview && git fetch -q origin && git checkout -q --detach origin/factory/issue-5-run-N`. Click Next on the empty form. Fix each field. | "The code the agents just wrote. Next is blocked, every error is spelled out, and screen readers hear it too." |
| **5:00** | **Tab 6, WorkBoard preview.** In Terminal 3: `cd ~/taskforge-preview && git fetch -q origin && git checkout -q --detach origin/factory/issue-7-run-N`. Tick **High**, type `invoice`. | "Meanwhile, the other product: the priority filter works and combines with search." |
| **5:20** | **Tab 7, GitHub.** Show one PR in each repo: CI checks, `Closes #…`, merge blocked. | "Each repo runs its own CI, and each needs a human approval. The factory can't merge its own work." |
| 5:40–9:30 | Slides 7–13 | Trust, governance, adoption. |
| **9:30** | **Tab 4:** #6 shows "PR awaiting human review". **Tab 5:** check out #6's branch. Show **Fax number** gone, **Phone number** added, Company name now required. | "That finished while I was talking. Three pull requests, two products, all waiting for a human. AI did the work; a human still decides." |

## If something goes wrong

| Problem | What to do and say |
|---|---|
| Runs are slower than in rehearsal | Two runs share the model limit. Narrate the live cards. Skip the checkout and show the preview as it is: "Here's last night's run of the same request." |
| One run fails or hits a limit | "The control worked: no pull request, and the issue is flagged for a human." Carry on with the other product. Check out its backup branch in the preview instead (see below). |
| #6 isn't done by 9:30 | Show it running: "Still working, and still nothing merges without me." |
| Network down | Switch to the hotspot. Otherwise play the recording. |
| The two-app factory misbehaves | Restart TaskForge without `PROJECTS_CONFIG_PATH` and follow the single-app runbook (WorkBoard #7 only). |

## After the talk

```sh
git -C ~/Projects/taskforge-demo worktree remove --force ~/taskforge-preview
git -C ~/Projects/onboarding-wizard worktree remove --force ~/onboarding-preview
```

## Rehearsal, 9–10 Dec

| Issue | Time | Tokens | Attempts | Backup branch |
|---|---|---|---|---|
| WorkBoard #7 | 1m54s | 119k | 1 | `backup/issue-7-run-10` (also `-run-7`, `-run-4`) |
| Onboarding #5 | 3m03s | 192k | 1 | `backup/issue-5-run-9` |
| Onboarding #6 | 3m16s | 398k | 1 | `backup/issue-6-run-14` |

**Final dry run, 11 Dec, the whole script through the UI:**

| Issue | Time | Tokens | Attempts | Backup branch |
|---|---|---|---|---|
| WorkBoard #7 | 2m22s | 120k | 1 | `backup/issue-7-run-7b` |
| Onboarding #5 | 2m52s | 166k | 1 | `backup/issue-5-run-6` |
| Onboarding #6 | 4m00s | 480k | 1 | `backup/issue-6-run-8` |

#5 and #7 ran at the same time. #6 started as #5 finished. In the final dry run the last PR (#6) was ready about 7.3 minutes after Start: on stage that is about 8:20, still before the 9:30 reveal, but with about a minute less slack than on the 10th. Start #6 as soon as #5's card says "PR awaiting human review". The preview checkout for a backup is `git checkout -q --detach origin/backup/<name>`.

## Things to know

- Run numbers are shared across both products, so the run number in a branch name (`-run-N`) is unknown in advance. Always read the branch off the run card before typing a checkout.
- #5 and #6 are built from the same `main`, so their PRs may conflict when merged. That's fine for the demo; merge one and rebase the other afterwards.
- Be explicit about names: the **TaskForge Board** (GitHub issues) versus the two **products** the factory changes.
