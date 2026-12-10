import { CircleCheck, CircleDashed, CircleX, ExternalLink, FileCode, FileDiff, FlaskConical, GitPullRequest, ListChecks, ShieldCheck, UserCheck } from 'lucide-react';
import type { ReactNode } from 'react';
import { Badge, type Tone } from '@/components/ui/badge';
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs';
import type { PrState, RunDetail } from '@/services/types';
import { DiffView } from './DiffView';

const CHECK_NAMES: Record<string, string> = { unit_tests: 'Unit tests', acceptance_tests: 'Acceptance tests (human-written)', typecheck: 'Type check', lint: 'Lint' };

function Result({ state }: { state: 'passed' | 'failed' | 'not_run' }) {
  if (state === 'passed') return <Badge tone="green"><CircleCheck size={12} /> Passed</Badge>;
  if (state === 'failed') return <Badge tone="red"><CircleX size={12} /> Failed</Badge>;
  return <Badge><CircleDashed size={12} /> Not run</Badge>;
}

const sevTone = (s: string): Tone => ({ critical: 'red', high: 'red', medium: 'amber', low: 'blue', info: 'neutral' } as Record<string, Tone>)[s] ?? 'neutral';

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="mb-5">
      <h4 className="mb-2 text-[12px] font-semibold uppercase tracking-wide text-ink-faint">{title}</h4>
      {children}
    </div>
  );
}

export function VerificationPanel({ detail, prState }: { detail: RunDetail | null; prState?: PrState }) {
  const c = detail?.context ?? {};
  const v = c.verification;
  const plan = c.plan;
  const req = c.requirement as { summary?: string; acceptance_criteria?: string[]; risks?: string[]; assumptions?: string[] } | undefined;
  const expected = ['unit_tests', ...(c.acceptance_file ? ['acceptance_tests'] : []), 'typecheck', 'lint'];

  return (
    <Tabs defaultValue="plan">
      <TabsList>
        <TabsTrigger value="plan"><ListChecks size={14} /> Plan</TabsTrigger>
        <TabsTrigger value="files"><FileCode size={14} /> Files ({c.changed_files?.length ?? 0})</TabsTrigger>
        <TabsTrigger value="diff"><FileDiff size={14} /> Diff</TabsTrigger>
        <TabsTrigger value="tests"><FlaskConical size={14} /> Tests</TabsTrigger>
        <TabsTrigger value="security"><ShieldCheck size={14} /> Security</TabsTrigger>
        <TabsTrigger value="review"><UserCheck size={14} /> Review</TabsTrigger>
        <TabsTrigger value="pr"><GitPullRequest size={14} /> Pull request</TabsTrigger>
      </TabsList>
      <div className="p-5">
        <TabsContent value="plan">
          {!req && !plan && <p className="text-[13px] text-ink-faint">The Product Analyst and Solution Architect outputs appear here.</p>}
          {req && (
            <Section title="Requirement (Product Analyst)">
              <p className="text-[13.5px] text-ink">{req.summary}</p>
              <ol className="mt-2 list-decimal space-y-1 pl-5 text-[13px] text-ink-soft">{req.acceptance_criteria?.map((a, i) => <li key={i}>{a}</li>)}</ol>
            </Section>
          )}
          {plan && (
            <Section title="Implementation plan (Solution Architect)">
              <Prose text={plan.approach} />
              <div className="mt-3 grid gap-2 md:grid-cols-2">
                {plan.files_to_change.map((f) => (
                  <div key={f.path} className="rounded-lg border border-line px-3 py-2">
                    <div className="font-mono text-[12px] text-ink">{f.path}</div>
                    <div className="text-[12.5px] text-ink-soft">{f.change}</div>
                  </div>
                ))}
              </div>
              <ol className="mt-3 list-decimal space-y-1 pl-5 text-[13px] text-ink-soft">{plan.steps.map((s, i) => <li key={i}>{s}</li>)}</ol>
              {!!plan.risks?.length && <p className="mt-2 text-[12.5px] text-amber">Risks: {plan.risks.join('; ')}</p>}
            </Section>
          )}
        </TabsContent>

        <TabsContent value="files">
          {c.changed_files?.length ? (
            <ul className="divide-y divide-line rounded-xl border border-line">
              {c.changed_files.map((f) => <li key={f} className="px-3 py-2 font-mono text-[12.5px]">{f}</li>)}
            </ul>
          ) : <p className="text-[13px] text-ink-faint">No files changed yet.</p>}
          {c.branch && <p className="mt-3 text-[12.5px] text-ink-soft">Branch <span className="font-mono text-ink">{c.branch}</span>, in an isolated worktree. Main is never modified.</p>}
        </TabsContent>

        <TabsContent value="diff"><DiffView diff={detail?.diff ?? ''} /></TabsContent>

        <TabsContent value="tests">
          <Section title={v ? `Deterministic checks · attempt ${v.attempt}` : 'Deterministic checks'}>
            <div className="divide-y divide-line rounded-xl border border-line">
              {expected.map((name) => {
                const r = v?.checks[name];
                return (
                  <details key={name} className="group px-3 py-2.5">
                    <summary className="flex cursor-pointer list-none items-center justify-between gap-3">
                      <span className="text-[13px] font-medium">{CHECK_NAMES[name] ?? name} <span className="ml-1 font-mono text-[11.5px] text-ink-faint">{r?.command}</span></span>
                      <Result state={r ? (r.passed ? 'passed' : 'failed') : 'not_run'} />
                    </summary>
                    {r && <pre className="mt-2 max-h-72 overflow-auto rounded-lg bg-[#0f1b2d] p-3 text-[11.5px] leading-relaxed text-[#d6e2f0]">{r.output}</pre>}
                  </details>
                );
              })}
            </div>
          </Section>
          {!!c.verification_history?.length && (
            <Section title="Verification history (bounded fix loop)">
              <div className="flex flex-wrap gap-2">
                {c.verification_history.map((h) => (
                  <div key={h.attempt} className="rounded-lg border border-line px-3 py-2 text-[12.5px]">
                    <div className="font-semibold">Attempt {h.attempt}: {h.passed ? <span className="text-success">passed</span> : <span className="text-danger">failed</span>}</div>
                    <div className="text-ink-soft">{Object.entries(h.checks).filter(([, ok]) => !ok).map(([k]) => CHECK_NAMES[k] ?? k).join(', ') || 'all checks green'}</div>
                  </div>
                ))}
              </div>
            </Section>
          )}
        </TabsContent>

        <TabsContent value="security">
          <Section title="Deterministic scan (gates the PR)">
            {!v ? <Result state="not_run" /> : v.scan.length === 0 ? <Badge tone="green"><CircleCheck size={12} /> No findings</Badge> : (
              <ul className="space-y-2">{v.scan.map((f, i) => <li key={i} className="flex items-center gap-2 text-[13px]"><Badge tone={sevTone(f.severity)}>{f.severity}</Badge>{f.rule}<span className="font-mono text-[11.5px] text-ink-faint">{f.file}</span>{f.blocking && <Badge tone="red">blocking</Badge>}</li>)}</ul>
            )}
          </Section>
          <Section title="Security Reviewer (advisory, LLM)">
            {!v?.security ? <p className="text-[13px] text-ink-faint">Not available yet.</p> : (
              <>
                <p className="text-[13px]"><b>{v.security.recommendation.replace('_', ' ')}</b>{v.security.summary ? `: ${v.security.summary}` : ''}</p>
                <ul className="mt-2 space-y-2">{v.security.findings.map((f, i) => <li key={i} className="rounded-lg border border-line p-3 text-[13px]"><div className="flex items-center gap-2"><Badge tone={sevTone(f.severity)}>{f.severity}</Badge><b>{f.title}</b></div><p className="mt-1 text-ink-soft">{f.detail}</p>{f.suggestion && <p className="mt-1 text-[12.5px] text-teal">Suggestion: {f.suggestion}</p>}</li>)}</ul>
              </>
            )}
          </Section>
        </TabsContent>

        <TabsContent value="review">
          {!v?.qa ? <p className="text-[13px] text-ink-faint">QA's analysis appears after verification.</p> : (
            <>
              <Section title={`QA recommendation: ${v.qa.recommendation.replace('_', ' ')}`}>
                <div className="divide-y divide-line rounded-xl border border-line">
                  {v.qa.scenarios.map((s, i) => (
                    <div key={i} className="flex items-start justify-between gap-3 px-3 py-2 text-[13px]">
                      <div><div>{s.criterion}</div><div className="text-[12px] text-ink-faint">{s.covered_by}</div></div>
                      {s.covered ? <Badge tone="green">covered</Badge> : <Badge tone="amber">not covered</Badge>}
                    </div>
                  ))}
                </div>
              </Section>
              {!!v.qa.defects.length && (
                <Section title="Defects reported to the Developer">
                  <ul className="space-y-2">{v.qa.defects.map((d, i) => <li key={i} className="rounded-lg border border-danger/20 bg-danger-soft/40 p-3 text-[13px]"><b>{d.title}</b><p className="text-ink-soft">{d.detail}</p></li>)}</ul>
                </Section>
              )}
            </>
          )}
        </TabsContent>

        <TabsContent value="pr">
          {detail?.run.pr_url ? (
            <div className="space-y-4">
              <a href={detail.run.pr_url} target="_blank" rel="noreferrer" className="flex items-center justify-between rounded-xl border border-line p-4 hover:bg-canvas">
                <div>
                  <div className="text-[12px] text-ink-faint">Pull request #{detail.run.pr_number} · {detail.run.branch}</div>
                  <div className="text-[15px] font-semibold">{c.release?.pr_title}</div>
                </div>
                <ExternalLink size={16} className="text-ink-faint" />
              </a>
              <p className="text-[13.5px] text-ink-soft">{c.release?.summary}</p>
              {!!c.release?.reviewer_notes?.length && <Section title="For the human reviewer"><ul className="list-disc space-y-1 pl-5 text-[13px]">{c.release.reviewer_notes.map((n, i) => <li key={i}>{n}</li>)}</ul></Section>}
              {prState === 'merged' ? (
                <div className="flex items-start gap-3 rounded-xl border border-violet/30 bg-violet-soft p-4 text-[13px] text-violet">
                  <UserCheck size={18} className="mt-0.5 shrink-0" />
                  <div><b>Merged by a human.</b> The independent CI checks passed and a person approved and merged it; the merge closed the issue.</div>
                </div>
              ) : prState === 'closed' ? (
                <div className="flex items-start gap-3 rounded-xl border border-line bg-canvas p-4 text-[13px] text-ink-soft">
                  <UserCheck size={18} className="mt-0.5 shrink-0" />
                  <div><b>Closed without merging.</b> A human decided not to merge this pull request. The diff, checks and this run's record stay available.</div>
                </div>
              ) : (
                <div className="flex items-start gap-3 rounded-xl border border-amber/30 bg-amber-soft p-4 text-[13px] text-amber">
                  <UserCheck size={18} className="mt-0.5 shrink-0" />
                  <div><b>Awaiting human approval.</b> The issue stays open until a human merges. The factory's token cannot approve or merge, and branch protection requires the independent CI checks and a review.</div>
                </div>
              )}
            </div>
          ) : <p className="text-[13px] text-ink-faint">The Release Manager opens a pull request only after every mandatory check passes.</p>}
        </TabsContent>
      </div>
    </Tabs>
  );
}

/** Plan text from a model: keeps its line breaks, and shows "1. … 2. …" run together in one paragraph as a list. */
function Prose({ text }: { text: string }) {
  const parts = text.trim().split(/\s+(?=\d{1,2}\.\s)/);
  const items = parts.filter((p) => /^\d{1,2}\.\s/.test(p));
  if (items.length < 2) return <p className="whitespace-pre-line text-[13.5px] text-ink">{text.trim()}</p>;
  const intro = parts[0] && !/^\d{1,2}\.\s/.test(parts[0]) ? parts[0] : null;
  return (
    <div className="text-[13.5px] text-ink">
      {intro && <p className="mb-1.5 whitespace-pre-line">{intro}</p>}
      <ol className="list-decimal space-y-1 pl-5">{items.map((p, i) => <li key={i} className="whitespace-pre-line">{p.replace(/^\d{1,2}\.\s+/, '')}</li>)}</ol>
    </div>
  );
}
