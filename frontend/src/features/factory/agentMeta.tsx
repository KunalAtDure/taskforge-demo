import { ClipboardList, CodeXml, DraftingCompass, FlaskConical, GitPullRequest, ShieldCheck, type LucideIcon } from 'lucide-react';
import type { Tone } from '@/components/ui/badge';
import type { Execution, PrState, RunState, RunSummary } from '@/services/types';

export const AGENT_META: Record<string, { icon: LucideIcon; tone: Tone; color: string; soft: string; short: string }> = {
  analyst: { icon: ClipboardList, tone: 'blue', color: '#2563eb', soft: '#e8f0fe', short: 'Requirements' },
  architect: { icon: DraftingCompass, tone: 'violet', color: '#7c3aed', soft: '#f1eafe', short: 'Planning' },
  developer: { icon: CodeXml, tone: 'teal', color: '#0d9488', soft: '#e0f5f2', short: 'Implementation' },
  qa: { icon: FlaskConical, tone: 'blue', color: '#2563eb', soft: '#e8f0fe', short: 'Testing' },
  security: { icon: ShieldCheck, tone: 'teal', color: '#0d9488', soft: '#e0f5f2', short: 'Review' },
  release: { icon: GitPullRequest, tone: 'violet', color: '#7c3aed', soft: '#f1eafe', short: 'Pull request' },
};

export const PROVIDER_LABEL: Record<string, string> = { ollama: 'Ollama', anthropic: 'Anthropic', openai: 'OpenAI', gemini: 'Gemini' };

export type AgentState = 'idle' | 'queued' | 'running' | 'waiting' | 'completed' | 'failed' | 'requires_human';

export const STATE_STYLE: Record<AgentState, { label: string; tone: Tone }> = {
  idle: { label: 'Idle', tone: 'neutral' },
  queued: { label: 'Queued', tone: 'neutral' },
  running: { label: 'Running', tone: 'blue' },
  waiting: { label: 'Waiting', tone: 'amber' },
  completed: { label: 'Completed', tone: 'green' },
  failed: { label: 'Failed', tone: 'red' },
  requires_human: { label: 'Requires human input', tone: 'amber' },
};

export const RUN_STATE_LABEL: Record<RunState, string> = {
  queued: 'Queued', preparing: 'Preparing workspace', analysing: 'Analysing requirement', planning: 'Planning',
  implementing: 'Implementing', verifying: 'Verifying', fixing: 'Fix loop', releasing: 'Releasing',
  pr_created: 'PR awaiting human review', failed: 'Failed', requires_human: 'Requires human input', cancelled: 'Cancelled',
};

/** Pull request states are keyed "<project>:<number>": numbers repeat across repositories. */
export const prKey = (run: Pick<RunSummary, 'pr_number' | 'project'>) => `${run.project || 'workboard'}:${run.pr_number}`;

/** A run's status for display: once its PR is merged or closed on GitHub, say so instead of "awaiting review". */
export function runStatus(run: Pick<RunSummary, 'state' | 'pr_number' | 'project'>, prStates?: Record<string, PrState> | null): { label: string; tone: Tone } {
  const pr = run.state === 'pr_created' && run.pr_number ? prStates?.[prKey(run)] : undefined;
  if (pr === 'merged') return { label: 'PR merged', tone: 'violet' };
  if (pr === 'closed') return { label: 'PR closed without merging', tone: 'neutral' };
  const tone: Tone = run.state === 'pr_created' ? 'green' : run.state === 'failed' ? 'red' : run.state === 'requires_human' || run.state === 'cancelled' ? 'amber' : 'blue';
  return { label: RUN_STATE_LABEL[run.state], tone };
}

export const ACTIVE_STATES: RunState[] = ['queued', 'preparing', 'analysing', 'planning', 'implementing', 'verifying', 'fixing', 'releasing'];

const ORDER = ['analyst', 'architect', 'developer', 'qa', 'security', 'release'];
const STAGE_OF: Record<string, number> = { queued: 0, preparing: 0, analysing: 1, planning: 2, implementing: 3, fixing: 3, verifying: 4, releasing: 5 };

/** An agent's state in a run, derived only from recorded executions and the run's state. */
export function agentState(agentId: string, executions: Execution[], runState: RunState | undefined): AgentState {
  const mine = executions.filter((e) => e.agent_id === agentId);
  const latest = mine[mine.length - 1];
  if (!runState) return 'idle';
  const active = ACTIVE_STATES.includes(runState);
  if (latest) {
    if (latest.status === 'running') return 'running';
    if (latest.status === 'failed') return 'failed';
    if (latest.status === 'requires_human') return 'requires_human';
    if (latest.status === 'completed') {
      // QA/Security that finished while the developer fixes are waiting for the next verification
      if (active && (agentId === 'qa' || agentId === 'security') && (runState === 'fixing' || runState === 'implementing')) return 'waiting';
      if (active && agentId === 'developer' && runState === 'verifying') return 'waiting';
      return 'completed';
    }
  }
  if (!active) return 'idle';
  const stage = STAGE_OF[runState] ?? 0;
  const myStage = ORDER.indexOf(agentId) + 1 - (agentId === 'security' ? 1 : 0) - (agentId === 'release' ? 1 : 0);
  return myStage > stage ? 'queued' : 'waiting';
}
