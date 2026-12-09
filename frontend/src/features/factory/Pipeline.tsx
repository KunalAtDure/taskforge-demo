import { CircleCheck, GitPullRequest, ShieldCheck, UserCheck, Workflow } from 'lucide-react';
import type { ReactNode } from 'react';
import { cn } from '@/lib/utils';
import type { Agent, PrState, RunDetail } from '@/services/types';
import { AgentCard } from './AgentCard';
import { ACTIVE_STATES, agentState, RUN_STATE_LABEL, type AgentState } from './agentMeta';

function Connector({ active, done, vertical, label }: { active: boolean; done: boolean; vertical?: boolean; label?: string }) {
  const color = active ? '#2563eb' : done ? '#9fb3cc' : '#dde4ee';
  return (
    <div className={cn('relative flex items-center justify-center', vertical ? 'h-8 w-full' : cn('h-full shrink-0', label ? 'w-14' : 'w-8'))} aria-hidden>
      <svg className={vertical ? 'h-8 w-4' : 'h-4 w-8'} viewBox={vertical ? '0 0 16 32' : '0 0 32 16'}>
        {vertical ? (
          <line x1="8" y1="0" x2="8" y2="32" stroke={color} strokeWidth="2" className={active ? 'connector-active' : ''} />
        ) : (
          <>
            <line x1="0" y1="8" x2="26" y2="8" stroke={color} strokeWidth="2" className={active ? 'connector-active' : ''} />
            <path d="M24 3 L31 8 L24 13" fill="none" stroke={color} strokeWidth="2" />
          </>
        )}
      </svg>
      {label && <span className="absolute top-1/2 mt-2.5 whitespace-nowrap text-[10px] font-medium text-ink-faint">{label}</span>}
    </div>
  );
}

function StepNode({ icon, title, detail, tone }: { icon: ReactNode; title: string; detail: string; tone: 'idle' | 'active' | 'done' | 'failed' | 'waiting' }) {
  const styles = {
    idle: 'border-line bg-white text-ink-faint',
    active: 'border-brand/50 bg-brand-soft text-brand pulse-ring',
    done: 'border-success/30 bg-success-soft text-success',
    failed: 'border-danger/30 bg-danger-soft text-danger',
    waiting: 'border-amber/30 bg-amber-soft text-amber',
  }[tone];
  return (
    <div className={cn('flex min-w-0 flex-1 items-center gap-2.5 rounded-xl border px-3 py-2.5', styles)}>
      <div className="shrink-0">{icon}</div>
      <div className="min-w-0">
        <div className="text-[13px] font-semibold leading-tight text-ink">{title}</div>
        <div className="mt-0.5 text-[11.5px] leading-snug">{detail}</div>
      </div>
    </div>
  );
}

export function Pipeline({ agents, detail, onSelect, maxAttempts, prState, stateLabel }: { agents: Agent[]; detail: RunDetail | null; onSelect: (id: string) => void; maxAttempts: number; prState?: PrState; stateLabel?: string }) {
  const ex = detail?.executions ?? [];
  const runState = detail?.run.state;
  const st = (id: string): AgentState => agentState(id, ex, runState);
  const byId = Object.fromEntries(agents.map((a) => [a.id, a]));
  const card = (id: string, compact?: boolean) =>
    byId[id] ? <AgentCard agent={byId[id]} state={st(id)} executions={ex.filter((e) => e.agent_id === id)} onClick={() => onSelect(id)} compact={compact} showAvailability={!runState || ACTIVE_STATES.includes(runState)} /> : null;
  const done = (id: string) => ['completed', 'waiting'].includes(st(id));
  const running = (id: string) => st(id) === 'running';

  const v = detail?.context.verification;
  const devAttempts = ex.filter((e) => e.agent_id === 'developer').length;
  const fixing = runState === 'fixing' || (running('developer') && devAttempts > 1);
  const gateTone = !v ? 'idle' : runState === 'verifying' ? 'active' : v.passed ? 'done' : 'failed';
  const prTone = detail?.run.pr_url ? 'done' : running('release') ? 'active' : 'idle';
  const awaiting = detail?.run.state === 'pr_created';
  const humanTone = !awaiting ? 'idle' : prState === 'merged' ? 'done' : prState === 'closed' ? 'idle' : 'waiting';
  const humanDetail = !awaiting ? 'Required before merge' : prState === 'merged' ? 'Approved and merged by a human' : prState === 'closed' ? 'Closed without merging' : 'Awaiting review: the factory cannot merge';

  return (
    <div className="rounded-2xl border border-line bg-[linear-gradient(180deg,#fbfcfe,#f5f8fc)] p-4">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-2 rounded-xl border border-line bg-white px-4 py-2.5">
        <div className="flex items-center gap-2 text-[13px] font-semibold text-ink">
          <Workflow size={16} className="text-violet" /> Orchestrator
          <span className="font-normal text-ink-soft">owns workflow state and every handoff</span>
        </div>
        <div className="flex items-center gap-3 text-[12px] text-ink-soft">
          <span>State: <b className="text-ink">{runState ? stateLabel ?? RUN_STATE_LABEL[runState] : 'No run selected'}</b></span>
          <span>Developer attempt <b className="text-ink">{Math.max(devAttempts, 0)}/{maxAttempts}</b></span>
        </div>
      </div>

      <div className="grid grid-cols-1 gap-3 md:grid-cols-2 xl:grid-cols-[minmax(0,1fr)_auto_minmax(0,1fr)_auto_minmax(0,1fr)_auto_minmax(0,1fr)] xl:items-center xl:gap-x-0">
        {card('analyst')}
        <div className="hidden xl:flex xl:items-center"><Connector active={running('architect')} done={done('analyst')} /></div>
        {card('architect')}
        <div className="hidden xl:flex xl:items-center"><Connector active={running('developer') && !fixing} done={done('architect')} /></div>
        <div className="relative flex min-w-0">
          {card('developer')}
          {fixing && (
            <div className="absolute -bottom-6 left-0 right-0 text-center text-[11px] font-semibold text-amber">↺ fix loop: findings returned to the Developer</div>
          )}
        </div>
        <div className="hidden xl:flex xl:flex-col xl:items-center xl:justify-center">
          <Connector active={running('qa') || running('security')} done={done('developer')} label="parallel" />
        </div>
        <div className="flex min-w-0 flex-col gap-3">
          {card('qa', true)}
          {card('security', true)}
        </div>
      </div>

      <div className="mt-8 grid grid-cols-1 items-center gap-3 md:grid-cols-2 xl:grid-cols-[minmax(0,1fr)_auto_minmax(0,1fr)_auto_minmax(0,1fr)_auto_minmax(0,1fr)] xl:gap-x-0">
        <StepNode
          icon={<ShieldCheck size={18} />}
          title="Independent verification"
          detail={!v ? 'Tests, type check, lint, scan' : v.passed ? `Passed on attempt ${v.attempt}` : `Failed on attempt ${v.attempt}`}
          tone={gateTone}
        />
        <div className="hidden xl:block"><Connector active={running('release')} done={!!v?.passed} /></div>
        <div className="min-w-0">{card('release', true)}</div>
        <div className="hidden xl:block"><Connector active={false} done={!!detail?.run.pr_url} /></div>
        <StepNode icon={<GitPullRequest size={18} />} title="Pull request" detail={detail?.run.pr_number ? `#${detail.run.pr_number} opened, linked to the issue` : 'Not created'} tone={prTone} />
        <div className="hidden xl:block"><Connector active={false} done={humanTone === 'waiting'} /></div>
        <StepNode
          icon={awaiting ? <UserCheck size={18} /> : <CircleCheck size={18} />}
          title="Human approval"
          detail={humanDetail}
          tone={humanTone}
        />
      </div>
    </div>
  );
}
