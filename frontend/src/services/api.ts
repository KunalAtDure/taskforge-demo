import type { ActivityItem, Agent, BoardMetrics, FactoryEvent, PrState, Project, ProviderStatus, Readiness, RunDetail, RunSummary, Task } from './types';

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`/api${path}`, { headers: { 'Content-Type': 'application/json' }, ...init });
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const body = await res.json();
      detail = typeof body.detail === 'string' ? body.detail : JSON.stringify(body.detail);
    } catch {
      /* not JSON */
    }
    throw new ApiError(res.status, detail);
  }
  return res.json() as Promise<T>;
}

const json = (body: unknown) => JSON.stringify(body);
/** ?project=<id>; omitted for the primary project (WorkBoard) */
const q = (project?: string | null) => (project ? `?project=${encodeURIComponent(project)}` : '');

export const api = {
  readiness: () => request<Readiness>('/readiness'),
  overview: () =>
    request<{
      factory: { active_runs: number; prs_created: number; successful_runs: number; failed_runs: number; cancelled_runs: number; avg_duration_seconds: number | null; tokens_total: number; cost_total: number; runs_by_day: { day: string; pr_created: number; stopped: number }[]; by_project?: { id: string; name: string; runs: number; prs_created: number }[] };
      board: BoardMetrics | null;
      board_error: string | null;
      activity: FactoryEvent[];
      mode: string;
    }>('/overview'),
  projects: () => request<{ projects: Project[] }>('/projects'),
  board: (project?: string | null) => request<{ source: string; tasks: Task[]; metrics: BoardMetrics }>(`/board${q(project)}`),
  task: (n: number, project?: string | null) => request<{ task: Task; activity: ActivityItem[] }>(`/board/tasks/${n}${q(project)}`),
  createTask: (body: Partial<Task> & { title: string }, project?: string | null) => request<Task>(`/board/tasks${q(project)}`, { method: 'POST', body: json(body) }),
  updateTask: (n: number, body: Partial<Task>, project?: string | null) => request<Task>(`/board/tasks/${n}${q(project)}`, { method: 'PATCH', body: json(body) }),
  factoryIssues: (project?: string | null) => request<{ issues: Task[]; eligible: number[] }>(`/github/issues${q(project)}`),
  seed: () => request<{ created: number[]; skipped: number[]; labels: number }>('/github/seed', { method: 'POST' }),
  agents: () => request<{ agents: Agent[]; providers: Record<string, ProviderStatus> }>('/agents'),
  updateAgent: (id: string, body: Partial<Pick<Agent, 'provider' | 'model' | 'enabled' | 'temperature'>>) =>
    request<Agent>(`/agents/${id}`, { method: 'PUT', body: json(body) }),
  runs: (project?: string | null) => request<{ runs: RunSummary[] }>(`/runs${q(project)}`),
  runPullRequests: () => request<{ pull_requests: Record<string, PrState> }>('/runs/pull-requests'),
  run: (id: number) => request<RunDetail>(`/runs/${id}`),
  startRun: (issue_number: number, project?: string | null) => request<RunSummary>('/runs', { method: 'POST', body: json({ issue_number, project }) }),
  cancelRun: (id: number) => request<{ ok: boolean }>(`/runs/${id}/cancel`, { method: 'POST' }),
};
