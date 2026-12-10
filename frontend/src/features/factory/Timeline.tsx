import { Activity, CircleCheck, CircleX, GitBranch, GitPullRequest, Hand, Play, RotateCcw, Wrench, Cpu, ArrowRight } from 'lucide-react';
import { useEffect, useRef } from 'react';
import { Badge } from '@/components/ui/badge';
import { cn, timeOf } from '@/lib/utils';
import type { FactoryEvent } from '@/services/types';
import { AGENT_META } from './agentMeta';

function iconFor(e: FactoryEvent) {
  if (e.type.startsWith('git')) return <GitBranch size={13} />;
  if (e.type === 'github.pr') return <GitPullRequest size={13} />;
  if (e.type === 'verification.failed' || e.type === 'agent.failed') return <CircleX size={13} />;
  if (e.type === 'verification.passed' || e.type === 'agent.completed') return <CircleCheck size={13} />;
  if (e.type === 'feedback') return <RotateCcw size={13} />;
  if (e.type === 'handoff') return <ArrowRight size={13} />;
  if (e.type === 'agent.started') return <Play size={13} />;
  if (e.type === 'tool.call') return <Wrench size={13} />;
  if (e.type === 'llm.call') return <Cpu size={13} />;
  if (e.type.includes('human') || e.type === 'run.ended') return <Hand size={13} />;
  return <Activity size={13} />;
}

function toneFor(e: FactoryEvent): string {
  if (e.type === 'verification.failed' || e.type === 'agent.failed' || (e.type === 'check.result' && e.data.passed === false) || (e.type === 'tool.call' && e.data.ok === false)) return 'text-danger bg-danger-soft';
  if (e.type === 'verification.passed' || (e.type === 'check.result' && e.data.passed === true)) return 'text-success bg-success-soft';
  if (e.type === 'feedback' || e.type.includes('human')) return 'text-amber bg-amber-soft';
  if (e.type === 'github.pr' || e.type === 'handoff') return 'text-violet bg-violet-soft';
  return 'text-ink-soft bg-[#eef2f7]';
}

/** follow: keep the newest (last) event in view, like a live log. Off for newest-first feeds. */
export function Timeline({ events, showDetail, follow = true }: { events: FactoryEvent[]; showDetail: boolean; follow?: boolean }) {
  const list = useRef<HTMLOListElement>(null);
  const shown = showDetail ? events : events.filter((e) => e.type !== 'llm.call' && e.type !== 'tool.call');
  useEffect(() => {
    // Scroll only the timeline's own container, never the page.
    const box = list.current?.parentElement;
    if (box && follow) box.scrollTop = box.scrollHeight;
  }, [shown.length, follow]);
  if (!shown.length) return <p className="px-4 py-8 text-center text-[13px] text-ink-faint">Events appear here as the run progresses.</p>;
  return (
    <ol ref={list} className="space-y-0.5 px-2 pb-2 pt-3">
      {shown.map((e) => {
        const agent = e.agent_id ? AGENT_META[e.agent_id] : null;
        return (
          <li key={e.id} className="flex gap-2.5 rounded-lg px-2 py-1.5 hover:bg-canvas">
            <span className={cn('mt-0.5 grid h-5 w-5 shrink-0 place-items-center rounded-md', toneFor(e))}>{iconFor(e)}</span>
            <div className="min-w-0 flex-1">
              <div className="flex items-center gap-2 text-[11px] text-ink-faint">
                <span className="font-mono">{timeOf(e.ts)}</span>
                {agent && e.agent_id && <span className="font-semibold" style={{ color: agent.color }}>{e.agent_id === 'qa' ? 'QA' : e.agent_id[0].toUpperCase() + e.agent_id.slice(1)}</span>}
                {!e.agent_id && <span className="font-semibold text-ink-soft">Orchestrator</span>}
                {e.app && <span className="truncate">· {e.app}</span>}
                {e.simulated && <Badge tone="amber" className="px-1.5 py-0 text-[10px]">SIM</Badge>}
              </div>
              <div className="break-words text-[12.5px] leading-snug text-ink">{e.type === 'run.state' ? `State → ${e.message.replace('_', ' ')}` : e.message}</div>
            </div>
          </li>
        );
      })}
    </ol>
  );
}
