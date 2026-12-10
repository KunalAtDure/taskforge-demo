import { ExternalLink } from 'lucide-react';
import { Badge } from '@/components/ui/badge';
import { ACTIVE_STATES, runStatus } from '@/features/factory/agentMeta';
import { useTick } from '@/features/factory/AgentCard';
import { cn, formatDuration, secondsBetween } from '@/lib/utils';
import type { PrState, Project } from '@/services/types';

/**
 * One tab per application the factory builds. With `showRuns`, each tab also shows that application's latest run,
 * live: two runs in two repositories can be watched side by side.
 */
export function ProjectSwitcher({ projects, selected, onSelect, showRuns, prStates }: { projects: Project[]; selected: string; onSelect: (id: string) => void; showRuns?: boolean; prStates?: Record<string, PrState> | null }) {
  const anyActive = projects.some((p) => p.latest_run && ACTIVE_STATES.includes(p.latest_run.state));
  useTick(!!showRuns && anyActive);
  if (projects.length < 2) return null;
  return (
    <div role="tablist" aria-label="Applications" className="flex flex-wrap gap-2">
      {projects.map((p) => {
        const run = p.latest_run;
        const active = !!run && ACTIVE_STATES.includes(run.state);
        const status = run ? runStatus(run, prStates) : null;
        const isSel = p.id === selected;
        return (
          <div
            key={p.id}
            className={cn(
              'flex min-w-[220px] items-stretch rounded-xl border bg-white transition-colors',
              isSel ? 'border-brand shadow-[var(--shadow-card)] ring-1 ring-brand/30' : 'border-line hover:border-line-strong',
            )}
          >
            <button role="tab" aria-selected={isSel} onClick={() => onSelect(p.id)} className="min-w-0 flex-1 px-3 py-2 text-left">
              <div className="flex items-center gap-2">
                {active && <span className="relative flex h-2 w-2"><span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-brand opacity-60" /><span className="relative inline-flex h-2 w-2 rounded-full bg-brand" /></span>}
                <span className={cn('text-[13.5px] font-semibold', isSel ? 'text-ink' : 'text-ink-soft')}>{p.name}</span>
                <span className="truncate font-mono text-[11px] text-ink-faint">{p.repo.split('/')[1] ?? p.repo}</span>
              </div>
              {showRuns && (
                <div className="mt-1 flex items-center gap-1.5 text-[11.5px] text-ink-faint">
                  {run && status ? (
                    <>
                      <span>Run #{run.id}</span>
                      <Badge tone={status.tone} className="px-1.5 py-0 text-[10.5px]">{status.label}</Badge>
                      {active && <span className="font-mono">{formatDuration(secondsBetween(run.started_at, null))}</span>}
                    </>
                  ) : <span>No runs yet</span>}
                </div>
              )}
            </button>
            {p.app_url && (
              <a href={p.app_url} target="_blank" rel="noreferrer" title={`Open the deployed ${p.name}`} className="grid place-items-center border-l border-line px-2.5 text-ink-faint hover:text-brand">
                <ExternalLink size={14} />
              </a>
            )}
          </div>
        );
      })}
    </div>
  );
}
