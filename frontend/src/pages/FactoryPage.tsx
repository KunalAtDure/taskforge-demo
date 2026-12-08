import { Ban, CircleAlert, ExternalLink, GitBranch, Play, Radio, RefreshCw, Timer } from 'lucide-react';
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Card, CardHeader } from '@/components/ui/card';
import { ErrorNote, PageHeader, Spinner } from '@/components/ui/feedback';
import { AgentDetail } from '@/features/factory/AgentDetail';
import { ACTIVE_STATES, RUN_STATE_LABEL } from '@/features/factory/agentMeta';
import { useTick } from '@/features/factory/AgentCard';
import { Pipeline } from '@/features/factory/Pipeline';
import { Timeline } from '@/features/factory/Timeline';
import { VerificationPanel } from '@/features/factory/VerificationPanel';
import { useApi } from '@/hooks/useApi';
import { useEventStream } from '@/hooks/useEventStream';
import { cn, formatDuration, formatTokens, secondsBetween } from '@/lib/utils';
import { api } from '@/services/api';
import type { FactoryEvent, RunDetail, Task } from '@/services/types';

const PRIORITY_TONE = { high: 'red', medium: 'amber', low: 'teal' } as const;

function IssuePicker({ selected, onSelect, disabled }: { selected: number | null; onSelect: (n: number) => void; disabled: boolean }) {
  const { data, error, loading, reload } = useApi(api.factoryIssues, []);
  if (loading) return <div className="p-5"><Spinner /></div>;
  if (error) return <div className="p-4"><ErrorNote>{error}</ErrorNote></div>;
  const issues = data?.issues ?? [];
  return (
    <div className="max-h-[280px] overflow-y-auto p-2">
      {issues.length === 0 && <p className="p-3 text-[13px] text-ink-faint">No open issues. Seed the demo issues on the GitHub Integration page.</p>}
      {issues.map((t: Task) => {
        const eligible = data?.eligible.includes(t.number);
        return (
          <button
            key={t.number}
            disabled={disabled || !eligible}
            onClick={() => onSelect(t.number)}
            className={cn(
              'mb-1 w-full rounded-xl border px-3 py-2.5 text-left transition-colors',
              selected === t.number ? 'border-brand bg-brand-soft' : 'border-transparent hover:border-line hover:bg-canvas',
              !eligible && 'cursor-not-allowed opacity-60',
            )}
          >
            <div className="flex items-center justify-between gap-2">
              <span className="font-mono text-[11.5px] text-ink-faint">#{t.number}</span>
              <div className="flex gap-1">
                <Badge tone={PRIORITY_TONE[t.priority]}>{t.priority}</Badge>
                {eligible ? <Badge tone="violet">factory:ready</Badge> : t.factory ? <Badge>{`factory:${t.factory}`}</Badge> : null}
              </div>
            </div>
            <div className="mt-1 text-[13px] font-medium leading-snug text-ink">{t.title}</div>
          </button>
        );
      })}
      <button onClick={reload} className="mt-1 flex w-full items-center justify-center gap-1.5 py-1.5 text-[12px] text-ink-faint hover:text-ink"><RefreshCw size={12} /> Refresh issues</button>
    </div>
  );
}

export function FactoryPage() {
  const { runId: runParam } = useParams();
  const navigate = useNavigate();
  const runId = runParam ? Number(runParam) : null;
  const { data: agentsData, reload: reloadAgents } = useApi(api.agents, []);
  const { data: ready } = useApi(api.readiness, []);
  const [detail, setDetail] = useState<RunDetail | null>(null);
  const [issue, setIssue] = useState<number | null>(null);
  const [starting, setStarting] = useState(false);
  const [startError, setStartError] = useState<string | null>(null);
  const [selectedAgent, setSelectedAgent] = useState<string | null>(null);
  const [showDetailEvents, setShowDetailEvents] = useState(false);
  const refetchTimer = useRef<number | null>(null);

  // No run in the URL: open the most recent one.
  useEffect(() => {
    if (runId) return;
    api.runs().then(({ runs }) => runs[0] && navigate(`/factory/${runs[0].id}`, { replace: true })).catch(() => undefined);
  }, [runId, navigate]);

  const load = useCallback(async () => {
    if (!runId) return;
    try {
      setDetail(await api.run(runId));
    } catch {
      setDetail(null);
    }
  }, [runId]);

  useEffect(() => {
    setDetail(null);
    load();
  }, [load]);

  const onEvent = useCallback(
    (e: FactoryEvent) => {
      if (e.type === 'run.created' && e.run_id && e.run_id !== runId) {
        navigate(`/factory/${e.run_id}`);
        return;
      }
      if (e.run_id !== runId) return;
      setDetail((d) => (d && !d.events.some((x) => x.id === e.id) ? { ...d, events: [...d.events, e] } : d));
      if (refetchTimer.current) window.clearTimeout(refetchTimer.current);
      refetchTimer.current = window.setTimeout(load, 250);
    },
    [runId, load, navigate],
  );
  const connected = useEventStream(onEvent);

  const run = detail?.run;
  const active = !!run && ACTIVE_STATES.includes(run.state);
  useTick(active);

  const start = async () => {
    if (!issue) return;
    setStarting(true);
    setStartError(null);
    try {
      const r = await api.startRun(issue);
      navigate(`/factory/${r.id}`);
      reloadAgents();
    } catch (e) {
      setStartError(e instanceof Error ? e.message : String(e));
    } finally {
      setStarting(false);
    }
  };

  const agents = agentsData?.agents ?? [];
  const agent = useMemo(() => agents.find((a) => a.id === selectedAgent) ?? null, [agents, selectedAgent]);
  const maxAttempts = (ready?.limits.max_fix_attempts ?? 2) + 1;

  return (
    <div>
      <PageHeader
        title="Factory Control Center"
        description="One GitHub issue, six specialised agents on different models, independent verification, and a pull request that waits for a human."
        actions={
          <span className={cn('inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-[12px] font-medium', connected ? 'bg-success-soft text-success' : 'bg-[#eef2f7] text-ink-faint')}>
            <Radio size={12} /> {connected ? 'Live events' : 'Reconnecting…'}
          </span>
        }
      />

      <div className="grid gap-5 xl:grid-cols-[280px_minmax(0,1fr)]">
        {/* Left: issue selection and run status */}
        <div className="space-y-5">
          <Card>
            <CardHeader title="1. Select an issue" description="Only issues labelled factory:ready can run." />
            <IssuePicker selected={issue} onSelect={setIssue} disabled={active} />
            <div className="border-t border-line p-4">
              <Button className="w-full" size="lg" onClick={start} disabled={!issue || starting || active}>
                {starting ? <Spinner className="text-white" /> : <Play size={16} />} Start Factory
              </Button>
              {ready && !ready.ready && ready.mode === 'live' && (
                <p className="mt-2 flex items-start gap-1.5 text-[12px] text-amber"><CircleAlert size={13} className="mt-0.5 shrink-0" /> Setup incomplete: see Settings. The run will refuse to start rather than fake progress.</p>
              )}
              {startError && <ErrorNote className="mt-3">{startError}</ErrorNote>}
            </div>
          </Card>

          {run && (
            <Card>
              <CardHeader
                title={<span className="flex items-center gap-2">Run #{run.id} {run.mode === 'simulation' && <Badge tone="amber">SIMULATION</Badge>}</span>}
                description={`#${run.issue_number} ${run.issue_title}`}
              />
              <div className="space-y-2.5 p-5 text-[13px]">
                <div className="flex justify-between"><span className="text-ink-soft">State</span><Badge tone={run.state === 'pr_created' ? 'green' : run.state === 'failed' ? 'red' : run.state === 'requires_human' || run.state === 'cancelled' ? 'amber' : 'blue'}>{RUN_STATE_LABEL[run.state]}</Badge></div>
                <div className="flex justify-between"><span className="text-ink-soft">Elapsed</span><span className="inline-flex items-center gap-1"><Timer size={12} />{formatDuration(secondsBetween(run.started_at, run.finished_at))}</span></div>
                <div className="flex justify-between"><span className="text-ink-soft">Tokens</span><span>{formatTokens(run.tokens_total)} / {formatTokens(ready?.limits.run_token_budget ?? 0)}</span></div>
                <div className="flex justify-between"><span className="text-ink-soft">Fix attempts</span><span>{run.fix_attempts} / {ready?.limits.max_fix_attempts ?? '–'}</span></div>
                {run.branch && <div className="flex justify-between gap-2"><span className="text-ink-soft">Branch</span><span className="inline-flex min-w-0 items-center gap-1 truncate font-mono text-[11.5px]"><GitBranch size={12} />{run.branch}</span></div>}
                {run.pr_url && <a href={run.pr_url} target="_blank" rel="noreferrer" className="flex items-center justify-between rounded-lg bg-violet-soft px-3 py-2 font-medium text-violet">Pull request #{run.pr_number} <ExternalLink size={13} /></a>}
                {run.error && <ErrorNote>{run.error}</ErrorNote>}
                {active && (
                  <Button variant="danger" size="sm" className="w-full justify-center" disabled={run.cancel_requested} onClick={() => api.cancelRun(run.id).then(load)}>
                    <Ban size={14} /> {run.cancel_requested ? 'Cancelling…' : 'Cancel run'}
                  </Button>
                )}
              </div>
            </Card>
          )}
        </div>

        {/* Main: pipeline, then verification beside the live timeline */}
        <div className="min-w-0 space-y-5">
          <Pipeline agents={agents} detail={detail} onSelect={setSelectedAgent} maxAttempts={maxAttempts} />
          <div className="grid gap-5 2xl:grid-cols-[minmax(0,1fr)_400px]">
            <Card className="min-w-0 overflow-hidden">
              <VerificationPanel detail={detail} />
            </Card>
            <Card className="flex max-h-[600px] flex-col">
              <CardHeader
                title="Execution timeline"
                description="Persisted events, streamed live"
                action={
                  <label className="flex items-center gap-1.5 whitespace-nowrap text-[12px] text-ink-soft">
                    <input type="checkbox" checked={showDetailEvents} onChange={(e) => setShowDetailEvents(e.target.checked)} /> tool and model calls
                  </label>
                }
              />
              <div className="mt-3 min-h-0 flex-1 overflow-y-auto border-t border-line">
                {runId && !detail ? <div className="p-5"><Spinner /></div> : <Timeline events={detail?.events ?? []} showDetail={showDetailEvents} />}
              </div>
            </Card>
          </div>
        </div>
      </div>

      <AgentDetail agent={agent} detail={detail} open={!!selectedAgent} onOpenChange={(o) => !o && setSelectedAgent(null)} />
    </div>
  );
}
