import { CircleCheck, CircleX } from 'lucide-react';
import { useState } from 'react';
import { Badge } from '@/components/ui/badge';
import { Sheet } from '@/components/ui/sheet';
import { cn, formatCost, formatDuration, formatTokens, secondsBetween, timeOf } from '@/lib/utils';
import type { Agent, RunDetail } from '@/services/types';
import { AGENT_META, PROVIDER_LABEL } from './agentMeta';

function Json({ value }: { value: unknown }) {
  return <pre className="max-h-80 overflow-auto whitespace-pre-wrap break-words rounded-lg bg-[#0f1b2d] p-3 text-[11.5px] leading-relaxed text-[#d6e2f0]">{JSON.stringify(value, null, 2).replace(/\\n/g, '\n')}</pre>;
}

export function AgentDetail({ agent, detail, open, onOpenChange }: { agent: Agent | null; detail: RunDetail | null; open: boolean; onOpenChange: (o: boolean) => void }) {
  const [attemptIdx, setAttemptIdx] = useState<number | null>(null);
  if (!agent) return null;
  const meta = AGENT_META[agent.id];
  const execs = detail?.executions.filter((e) => e.agent_id === agent.id) ?? [];
  const ex = execs[attemptIdx ?? execs.length - 1];
  const tools = detail?.tool_calls.filter((t) => t.execution_id === ex?.id) ?? [];
  const Icon = meta.icon;

  return (
    <Sheet
      open={open}
      onOpenChange={(o) => { onOpenChange(o); if (!o) setAttemptIdx(null); }}
      width="max-w-2xl"
      title={<span className="flex items-center gap-2.5"><span className="grid h-8 w-8 place-items-center rounded-lg" style={{ background: meta.soft, color: meta.color }}><Icon size={16} /></span>{agent.name}</span>}
      description={agent.role}
    >
      <div className="space-y-6 p-6">
        <div className="grid grid-cols-2 gap-3 text-[13px]">
          <div className="rounded-xl border border-line p-3"><div className="text-ink-faint">Configured model</div><div className="mt-0.5 break-all font-mono text-[12px]">{PROVIDER_LABEL[agent.provider]} · {agent.model}</div></div>
          <div className="rounded-xl border border-line p-3"><div className="text-ink-faint">Reported by provider</div><div className="mt-0.5 break-all font-mono text-[12px]">{ex?.simulated ? 'none (simulated)' : ex?.models_called?.join(', ') || '–'}</div></div>
          <div className="rounded-xl border border-line p-3"><div className="text-ink-faint">Tokens · calls</div><div className="mt-0.5">{formatTokens((ex?.prompt_tokens ?? 0) + (ex?.completion_tokens ?? 0))} · {ex?.llm_calls ?? 0}</div></div>
          <div className="rounded-xl border border-line p-3"><div className="text-ink-faint">Duration · cost</div><div className="mt-0.5">{formatDuration(secondsBetween(ex?.started_at, ex?.finished_at))} · {formatCost(ex?.cost, ex?.provider)}</div></div>
        </div>

        {execs.length > 1 && (
          <div className="flex gap-2">
            {execs.map((e, i) => (
              <button key={e.id} onClick={() => setAttemptIdx(i)} className={cn('rounded-lg border px-3 py-1 text-[12.5px]', (attemptIdx ?? execs.length - 1) === i ? 'border-brand bg-brand-soft text-brand' : 'border-line')}>
                Attempt {e.attempt}
              </button>
            ))}
          </div>
        )}

        {ex?.error && <div className="rounded-xl border border-danger/20 bg-danger-soft p-3 text-[13px] text-danger">{ex.error}</div>}
        {ex && <div className="text-[13px]"><span className="text-ink-faint">Current activity: </span>{ex.activity}</div>}

        <div>
          <h4 className="mb-2 text-[12px] font-semibold uppercase tracking-wide text-ink-faint">Instructions</h4>
          <p className="rounded-xl bg-canvas p-3 text-[13px] leading-relaxed text-ink-soft">{agent.instructions}</p>
        </div>
        {ex && (
          <>
            <div><h4 className="mb-2 text-[12px] font-semibold uppercase tracking-wide text-ink-faint">Input received</h4><Json value={ex.input} /></div>
            <div><h4 className="mb-2 text-[12px] font-semibold uppercase tracking-wide text-ink-faint">Structured output</h4>{ex.output ? <Json value={ex.output} /> : <p className="text-[13px] text-ink-faint">No output yet.</p>}</div>
            <div>
              <h4 className="mb-2 text-[12px] font-semibold uppercase tracking-wide text-ink-faint">Tool calls ({tools.length})</h4>
              {tools.length === 0 ? <p className="text-[13px] text-ink-faint">None.</p> : (
                <ul className="divide-y divide-line rounded-xl border border-line">
                  {tools.map((t) => (
                    <li key={t.id}>
                      <details className="px-3 py-2">
                        <summary className="flex cursor-pointer list-none items-center gap-2 text-[12.5px]">
                          {t.ok ? <CircleCheck size={13} className="text-success" /> : <CircleX size={13} className="text-danger" />}
                          <span className="font-mono font-medium">{t.tool}</span>
                          <span className="truncate font-mono text-ink-faint">{String(t.args.path ?? t.args.command ?? t.args.pattern ?? '')}</span>
                          <span className="ml-auto text-[11px] text-ink-faint">{timeOf(t.ts)} · {t.duration_ms}ms</span>
                        </summary>
                        <pre className="mt-2 max-h-56 overflow-auto whitespace-pre-wrap break-words rounded-lg bg-canvas p-2 text-[11.5px] text-ink-soft">{t.result}</pre>
                      </details>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </>
        )}
        {!ex && <Badge>This agent has not run in the selected run.</Badge>}
      </div>
    </Sheet>
  );
}
