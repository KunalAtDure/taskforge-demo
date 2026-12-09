import type { ActivityItem, Agent, BoardMetrics, FactoryEvent, PrState, ProviderStatus, Readiness, RunDetail, RunSummary, Task } from './types';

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

export const api = {
  readiness: () => request<Readiness>('/readiness'),
  overview: () =>
    request<{
      factory: { active_runs: number; prs_created: number; successful_runs: number; failed_runs: number; cancelled_runs: number; avg_duration_seconds: number | null; tokens_total: number; cost_total: number; runs_by_day: { day: string; pr_created: number; stopped: number }[] };
      board: BoardMetrics | null;
      board_error: string | null;
      activity: FactoryEvent[];
      mode: string;
    }>('/overview'),
  board: () => request<{ source: string; tasks: Task[]; metrics: BoardMetrics }>('/board'),
  task: (n: number) => request<{ task: Task; activity: ActivityItem[] }>(`/board/tasks/${n}`),
  createTask: (body: Partial<Task> & { title: string }) => request<Task>('/board/tasks', { method: 'POST', body: json(body) }),
  updateTask: (n: number, body: Partial<Task>) => request<Task>(`/board/tasks/${n}`, { method: 'PATCH', body: json(body) }),
  factoryIssues: () => request<{ issues: Task[]; eligible: number[] }>('/github/issues'),
  seed: () => request<{ created: number[]; skipped: number[]; labels: number }>('/github/seed', { method: 'POST' }),
  agents: () => request<{ agents: Agent[]; providers: Record<string, ProviderStatus> }>('/agents'),
  updateAgent: (id: string, body: Partial<Pick<Agent, 'provider' | 'model' | 'enabled' | 'temperature'>>) =>
    request<Agent>(`/agents/${id}`, { method: 'PUT', body: json(body) }),
  runs: () => request<{ runs: RunSummary[] }>('/runs'),
  runPullRequests: () => request<{ pull_requests: Record<string, PrState> }>('/runs/pull-requests'),
  run: (id: number) => request<RunDetail>(`/runs/${id}`),
  startRun: (issue_number: number) => request<RunSummary>('/runs', { method: 'POST', body: json({ issue_number }) }),
  cancelRun: (id: number) => request<{ ok: boolean }>(`/runs/${id}/cancel`, { method: 'POST' }),
};
