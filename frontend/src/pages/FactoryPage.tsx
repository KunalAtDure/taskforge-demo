import { Ban, CircleAlert, ExternalLink, GitPullRequest, Play, Radio, RefreshCw, Timer } from 'lucide-react';
import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Card, CardHeader } from '@/components/ui/card';
import { ErrorNote, PageHeader, Spinner } from '@/components/ui/feedback';
import { AgentDetail } from '@/features/factory/AgentDetail';
import { ACTIVE_STATES, prKey, runStatus } from '@/features/factory/agentMeta';
import { ProjectSwitcher } from '@/features/projects/ProjectSwitcher';
import { rememberProject, useSelectedProject } from '@/hooks/useProject';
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

type IssuesData = { issues: Task[]; eligible: number[] };

function IssuePicker({ data, error, loading, reload, selected, onSelect, disabled }: { data: IssuesData | null; error: string | null; loading: boolean; reload: () => void; selected: number | null; onSelect: (n: number) => void; disabled: boolean }) {
  if (loading && !data) return <div className="px-5 py-4"><Spinner /></div>;
  if (error) return <div className="px-5 py-4"><ErrorNote>{error}</ErrorNote></div>;
  const issues = data?.issues ?? [];
  // Runnable issues first, so the one to pick is on top
  const sorted = [...issues].sort((a, b) => Number(data?.eligible.includes(b.number)) - Number(data?.eligible.includes(a.number)));
  return (
    <div className="px-3 pb-2">
      <div className="max-h-[176px] overflow-y-auto">
      {issues.length === 0 && <p className="p-3 text-[13px] text-ink-faint">No open issues. Seed the demo issues on the GitHub Integration page.</p>}
      {sorted.map((t: Task) => {
        const eligible = data?.eligible.includes(t.number);
        return (
          <button
            key={t.number}
            disabled={disabled || !eligible}
            onClick={() => onSelect(t.number)}
            title={eligible ? undefined : 'Not labelled factory:ready'}
            className={cn(
              'mb-1 flex w-full items-center gap-2.5 rounded-xl border px-3 py-2 text-left transition-colors',
              selected === t.number ? 'border-brand bg-brand-soft' : 'border-transparent hover:border-line hover:bg-canvas',
              !eligible && 'cursor-not-allowed opacity-55',
              disabled && eligible && 'cursor-not-allowed',
            )}
          >
            <span className="w-7 shrink-0 font-mono text-[11.5px] text-ink-faint">#{t.number}</span>
            <span className="min-w-0 flex-1 truncate text-[13px] font-medium text-ink">{t.title}</span>
            <span className="flex shrink-0 gap-1">
              <Badge tone={PRIORITY_TONE[t.priority]}>{t.priority}</Badge>
              {eligible ? <Badge tone="violet">factory:ready</Badge> : t.factory ? <Badge>{`factory:${t.factory}`}</Badge> : null}
            </span>
          </button>
        );
      })}
      </div>
      <button onClick={reload} className="mt-0.5 flex w-full items-center justify-center gap-1.5 py-1 text-[12px] text-ink-faint hover:text-ink"><RefreshCw size={12} /> Refresh issues</button>
    </div>
  );
}

function Stat({ label, children, className }: { label: string; children: ReactNode; className?: string }) {
  return (
    <div className={cn('min-w-0 rounded-xl bg-canvas px-3 py-2', className)}>
      <div className="text-[11.5px] text-ink-faint">{label}</div>
      <div className="mt-0.5 truncate text-[13.5px] font-semibold text-ink">{children}</div>
    </div>
  );
}

export function FactoryPage() {
  const { runId: runParam } = useParams();
  const navigate = useNavigate();
  const runId = runParam ? Number(runParam) : null;
  const { data: agentsData, reload: reloadAgents } = useApi(api.agents, []);
  const { data: ready } = useApi(api.readiness, []);
  const [project, selectProject] = useSelectedProject();
  // Every application's latest run, polled and refreshed on events: both can be followed at once
  const projectsApi = useApi(api.projects, [], 5000);
  const projectList = projectsApi.data?.projects ?? [];
  const issues = useApi(() => api.factoryIssues(project), [project]);
  const [detail, setDetail] = useState<RunDetail | null>(null);
  const [issue, setIssue] = useState<number | null>(null);
  const [starting, setStarting] = useState(false);
  const [startError, setStartError] = useState<string | null>(null);
  const [selectedAgent, setSelectedAgent] = useState<string | null>(null);
  const [showDetailEvents, setShowDetailEvents] = useState(false);
  const refetchTimer = useRef<number | null>(null);

  // No run in the URL: open the selected application's most recent run.
  useEffect(() => {
    if (runId) return;
    setDetail(null);
    api.runs(project).then(({ runs }) => runs[0] && navigate(`/factory/${runs[0].id}?project=${project}`, { replace: true })).catch(() => undefined);
  }, [runId, project, navigate]);

  const switchProject = (id: string) => {
    if (id === project) return;
    rememberProject(id);
    setIssue(null);
    setStartError(null);
    navigate(`/factory?project=${id}`);
  };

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

  const reloadProjects = projectsApi.reload;
  const projectsTimer = useRef<number | null>(null);
  const onEvent = useCallback(
    (e: FactoryEvent) => {
      // Any run's progress updates the application tabs (debounced)
      if (projectsTimer.current) window.clearTimeout(projectsTimer.current);
      projectsTimer.current = window.setTimeout(reloadProjects, 400);
      const eventProject = (e.data?.project as string | undefined) ?? 'workboard';
      if (e.type === 'run.created' && e.run_id && e.run_id !== runId) {
        // Follow a new run only in the application on screen; the other one shows in its tab
        if (eventProject === project) navigate(`/factory/${e.run_id}?project=${project}`);
        return;
      }
      if (e.run_id !== runId) return;
      setDetail((d) => (d && !d.events.some((x) => x.id === e.id) ? { ...d, events: [...d.events, e] } : d));
      if (refetchTimer.current) window.clearTimeout(refetchTimer.current);
      refetchTimer.current = window.setTimeout(load, 250);
    },
    [runId, load, navigate, project, reloadProjects],
  );
  const connected = useEventStream(onEvent);

  // Opened from a link or History: show the run's own application
  const detailProject = detail?.run.project;
  useEffect(() => {
    if (detailProject && detailProject !== project) rememberProject(detailProject);
    if (detailProject && detailProject !== project) selectProject(detailProject);
  }, [detailProject]); // eslint-disable-line react-hooks/exhaustive-deps
  const run = detail && detail.run.project === project ? detail.run : undefined;
  const active = !!run && ACTIVE_STATES.includes(run.state);
  useTick(active);

  // Labels change when a run starts and ends: refresh which issues can run
  const reloadIssues = issues.reload;
  useEffect(() => {
    if (run?.state) reloadIssues();
  }, [run?.state, reloadIssues]);
  const eligible = issues.data?.eligible ?? [];
  // One runnable issue: select it, so Start is ready to press
  useEffect(() => {
    if (eligible.length === 1 && (issue === null || !eligible.includes(issue))) setIssue(eligible[0]);
    else if (issue !== null && !eligible.includes(issue)) setIssue(null);
  }, [eligible.join(','), issue]); // eslint-disable-line react-hooks/exhaustive-deps

  // What the human did with the PR (merged, closed), polled so a merge on GitHub shows up here
  const { data: prData } = useApi(api.runPullRequests, [run?.pr_number], 15000);
  const prState = run?.pr_number ? prData?.pull_requests[prKey(run)] : undefined;
  const status = run ? runStatus(run, prData?.pull_requests) : null;

  const start = async () => {
    if (!issue) return;
    setStarting(true);
    setStartError(null);
    try {
      const r = await api.startRun(issue, project);
      navigate(`/factory/${r.id}?project=${project}`);
      reloadProjects();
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
  const projectReady = ready?.projects?.find((p) => p.id === project);
  const current = projectList.find((p) => p.id === project);

  return (
    <div>
      <PageHeader
        title="Factory Control Center"
        description={
          <span className="inline-flex flex-wrap items-center gap-2">
            GitHub issues in, verified pull requests out: six agents, independent checks, and a human who decides.
            <span className={cn('inline-flex items-center gap-1.5 rounded-full px-2 py-0.5 text-[11.5px] font-medium', connected ? 'bg-success-soft text-success' : 'bg-[#eef2f7] text-ink-faint')}>
              <Radio size={11} /> {connected ? 'Live events' : 'Reconnecting…'}
            </span>
          </span>
        }
        actions={<ProjectSwitcher projects={projectList} selected={project} onSelect={switchProject} showRuns prStates={prData?.pull_requests} />}
      />

      {/* Top: pick an issue and start, beside the selected run's status. The pipeline gets the full width below. */}
      <div className="mb-5 grid gap-5 lg:grid-cols-2">
        <Card className="min-w-0">
          <CardHeader
            className="pb-3"
            title="1. Select an issue"
            description={active ? 'A run is in progress: one at a time.' : issue ? `#${issue} selected. Only factory:ready issues can run.` : 'Only issues labelled factory:ready can run.'}
            action={
              <Button size="lg" className="shrink-0" onClick={start} disabled={!(!!issue && eligible.includes(issue) && !starting && !active)}>
                {starting ? <Spinner className="text-white" /> : <Play size={16} />} Start Factory
              </Button>
            }
          />
          <IssuePicker {...issues} selected={issue} onSelect={setIssue} disabled={active} />
          {((projectReady && !projectReady.ready && ready?.mode === 'live') || startError) && (
            <div className="space-y-2 border-t border-line px-5 py-3">
              {projectReady && !projectReady.ready && ready?.mode === 'live' && (
                <p className="flex items-start gap-1.5 text-[12px] text-amber"><CircleAlert size={13} className="mt-0.5 shrink-0" /> Setup incomplete: see Settings. The run will refuse to start rather than fake progress.</p>
              )}
              {startError && <ErrorNote>{startError}</ErrorNote>}
            </div>
          )}
        </Card>

        {run ? (
          <Card className="min-w-0">
            <CardHeader
              className="pb-3"
              title={<span className="flex items-center gap-2">Run #{run.id} {run.mode === 'simulation' && <Badge tone="amber">SIMULATION</Badge>}{status && <Badge tone={status.tone}>{status.label}</Badge>}</span>}
              description={<span className="line-clamp-1">#{run.issue_number} {run.issue_title}</span>}
              action={
                run.pr_url ? (
                  <a href={run.pr_url} target="_blank" rel="noreferrer" className="inline-flex shrink-0 items-center gap-1.5 rounded-lg bg-violet-soft px-3 py-2 text-[13px] font-medium text-violet hover:bg-[#e7dcfd]">
                    <GitPullRequest size={14} /> PR #{run.pr_number} <ExternalLink size={12} />
                  </a>
                ) : active ? (
                  <Button variant="danger" size="sm" className="shrink-0" disabled={run.cancel_requested} onClick={() => api.cancelRun(run.id).then(load)}>
                    <Ban size={14} /> {run.cancel_requested ? 'Cancelling…' : 'Cancel run'}
                  </Button>
                ) : null
              }
            />
            <div className="grid grid-cols-2 gap-2 px-5 pb-5 2xl:grid-cols-4">
              <Stat label="Elapsed"><span className="inline-flex items-center gap-1"><Timer size={12} className="text-ink-faint" />{formatDuration(secondsBetween(run.started_at, run.finished_at))}</span></Stat>
              <Stat label="Tokens">{formatTokens(run.tokens_total)} <span className="font-normal text-ink-faint">/ {formatTokens(ready?.limits.run_token_budget ?? 0)}</span></Stat>
              <Stat label="Fix attempts">{run.fix_attempts} <span className="font-normal text-ink-faint">/ {ready?.limits.max_fix_attempts ?? '–'}</span></Stat>
              <Stat label="Branch"><span className="font-mono text-[12px] font-medium" title={run.branch ?? undefined}>{run.branch ?? '–'}</span></Stat>
              {run.error && <ErrorNote className="col-span-full">{run.error}</ErrorNote>}
            </div>
          </Card>
        ) : (
          <Card className="grid min-w-0 place-items-center p-6 text-center text-[13px] text-ink-faint">{current && !current.latest_run ? `No runs for ${current.name} yet. ` : ''}Pick an issue and press Start Factory: the run's status appears here.</Card>
        )}
      </div>

      <div className="space-y-5">
        <Pipeline agents={agents} detail={run ? detail : null} onSelect={setSelectedAgent} maxAttempts={maxAttempts} prState={prState} stateLabel={status?.label} />
        <div className="grid gap-5 2xl:grid-cols-[minmax(0,1fr)_440px]">
          <Card className="min-w-0 overflow-hidden">
            <VerificationPanel detail={run ? detail : null} prState={prState} />
          </Card>
          <Card className="flex max-h-[640px] min-w-0 flex-col">
            <CardHeader
              title="Execution timeline"
              description="Persisted events, streamed live"
              action={
                <label className="flex items-center gap-1.5 whitespace-nowrap text-[12px] text-ink-soft">
                  <input type="checkbox" checked={showDetailEvents} onChange={(e) => setShowDetailEvents(e.target.checked)} /> tool and model calls
                </label>
              }
            />
            <div className="mt-3 min-h-0 flex-1 overflow-y-auto border-t border-line [mask-image:linear-gradient(to_bottom,transparent,black_14px)]">
              {runId && !detail ? <div className="p-5"><Spinner /></div> : <Timeline events={run ? detail?.events ?? [] : []} showDetail={showDetailEvents} />}
            </div>
          </Card>
        </div>
      </div>

      <AgentDetail agent={agent} detail={detail} open={!!selectedAgent} onOpenChange={(o) => !o && setSelectedAgent(null)} />
    </div>
  );
}
