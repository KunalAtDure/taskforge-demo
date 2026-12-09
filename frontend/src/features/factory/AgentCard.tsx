import { Clock, Cpu, RotateCcw } from 'lucide-react';
import { useEffect, useState } from 'react';
import { Badge } from '@/components/ui/badge';
import { cn, formatDuration, formatTokens, secondsBetween } from '@/lib/utils';
import type { Agent, Execution } from '@/services/types';
import { AGENT_META, PROVIDER_LABEL, STATE_STYLE, type AgentState } from './agentMeta';

function outputSummary(agentId: string, out: Record<string, unknown> | null | undefined): string {
  if (!out) return '';
  const pick = (k: string) => (typeof out[k] === 'string' ? (out[k] as string) : '');
  switch (agentId) {
    case 'analyst': return pick('summary');
    case 'architect': return pick('approach');
    case 'developer': return pick('summary');
    case 'qa': return `Recommendation: ${pick('recommendation').replace('_', ' ')}` + (Array.isArray(out.defects) && out.defects.length ? ` · ${out.defects.length} defect(s)` : '');
    case 'security': return `Recommendation: ${pick('recommendation').replace('_', ' ')}` + (Array.isArray(out.findings) ? ` · ${out.findings.length} finding(s)` : '');
    case 'release': return pick('pr_title');
    default: return '';
  }
}

export function useTick(active: boolean) {
  const [, set] = useState(0);
  useEffect(() => {
    if (!active) return;
    const t = setInterval(() => set((n) => n + 1), 1000);
    return () => clearInterval(t);
  }, [active]);
}

export function AgentCard({ agent, state, executions, onClick, compact, showAvailability = true, className }: { className?: string; agent: Agent; state: AgentState; executions: Execution[]; onClick: () => void; compact?: boolean; showAvailability?: boolean }) {
  const meta = AGENT_META[agent.id];
  const Icon = meta.icon;
  const latest = executions[executions.length - 1];
  const running = state === 'running';
  useTick(running);
  const seconds = executions.reduce((sum, e) => sum + (secondsBetween(e.started_at, e.finished_at) ?? 0), 0);
  const tokens = executions.reduce((sum, e) => sum + e.prompt_tokens + e.completion_tokens, 0);
  const style = STATE_STYLE[state];
  const simulated = latest?.simulated;
  const called = latest?.models_called?.[latest.models_called.length - 1];
  const summary = outputSummary(agent.id, latest?.output);

  return (
    <button
      onClick={onClick}
      className={cn(
        'group relative flex w-full flex-col rounded-2xl border bg-white p-4 text-left transition-all hover:shadow-[var(--shadow-lift)] focus-visible:outline-2 focus-visible:outline-brand',
        running ? 'border-brand/50 shadow-[var(--shadow-lift)] pulse-ring' : state === 'failed' ? 'border-danger/40' : state === 'requires_human' ? 'border-amber/40' : 'border-line shadow-[var(--shadow-card)]',
        !agent.enabled && 'opacity-60',
        className,
      )}
      aria-label={`${agent.name}: ${style.label}`}
    >
      <div className="flex items-start gap-2.5">
        <div className="grid h-9 w-9 shrink-0 place-items-center rounded-xl" style={{ background: meta.soft, color: meta.color }}>
          <Icon size={18} />
        </div>
        <div className="min-w-0 flex-1">
          <div className="line-clamp-2 text-[14px] font-semibold leading-tight text-ink" title={agent.name}>{agent.name}</div>
          <div className="mt-1 flex flex-wrap items-center gap-1.5">
            <span className="text-[11.5px] text-ink-faint">{meta.short}</span>
            <Badge tone={style.tone}>{style.label}</Badge>
          </div>
        </div>
      </div>

      <div className="mt-3 flex flex-wrap items-center gap-1.5">
        <span className="inline-flex min-w-0 max-w-full items-center gap-1 rounded-md border border-line bg-canvas px-1.5 py-0.5 font-mono text-[11px] text-ink-soft" title={`${PROVIDER_LABEL[agent.provider] ?? agent.provider} · ${agent.model}`}>
          <Cpu size={11} className="shrink-0" /> <span className="truncate">{agent.model}</span>
        </span>
        {simulated && <Badge tone="amber">simulated · no model called</Badge>}
        {!simulated && called && <span className="text-[10.5px] text-success" title="Model reported by the provider">✓ called</span>}
        {showAvailability && !agent.available && !simulated && <Badge tone="red">model unavailable</Badge>}
      </div>

      {!compact && (
        <p className={cn('mt-2.5 line-clamp-2 min-h-[2.6em] text-[12.5px] leading-snug', latest?.error ? 'text-danger' : 'text-ink-soft')}>
          {latest?.error || (running ? latest?.activity : summary || latest?.activity) || 'Not started in this run'}
        </p>
      )}

      <div className="flex-1" />
      <div className="mt-3 h-1 overflow-hidden rounded-full bg-[#eef2f7]">
        <div
          className={cn('h-full rounded-full transition-all', running ? 'w-1/3 animate-[progress_1.4s_ease-in-out_infinite]' : state === 'completed' || state === 'waiting' ? 'w-full' : 'w-0')}
          style={{ background: state === 'failed' ? 'var(--color-danger)' : meta.color }}
        />
      </div>

      <div className="mt-2.5 flex items-center justify-between gap-2 whitespace-nowrap text-[11.5px] text-ink-faint">
        <span className="inline-flex items-center gap-1"><Clock size={11} /> {executions.length ? formatDuration(seconds) : '–'}</span>
        <span>{formatTokens(tokens)} tok</span>
        {executions.length > 1 && <span className="inline-flex items-center gap-1 text-amber"><RotateCcw size={11} /> ×{executions.length}</span>}
      </div>
    </button>
  );
}
