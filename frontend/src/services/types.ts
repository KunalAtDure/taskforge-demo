export type BoardStatus = 'todo' | 'in-progress' | 'completed';
export type Priority = 'low' | 'medium' | 'high';

export interface Task {
  number: number;
  title: string;
  status: BoardStatus;
  priority: Priority;
  labels: string[];
  factory: string | null;
  owner: string;
  due_date: string;
  overdue: boolean;
  description: string;
  acceptance_criteria: string[];
  url: string;
  created_at: string;
  updated_at: string;
  closed_at: string | null;
  comments: number;
}

export interface BoardMetrics {
  total: number;
  by_status: Record<BoardStatus, number>;
  open_by_priority: Record<Priority, number>;
  overdue: number;
  completion_rate: number;
  factory_eligible: number;
  by_project?: { id: string; name: string; total: number; completed: number; factory_eligible: number }[];
}

export interface ActivityItem { ts: string; actor: string; kind: string; text: string }

export interface FactoryEvent {
  id: number;
  run_id: number | null;
  ts: string;
  agent_id: string | null;
  type: string;
  message: string;
  data: Record<string, unknown>;
  simulated: boolean;
  /** Application name, on overview activity when several applications exist. */
  app?: string;
}

export interface Agent {
  id: string;
  name: string;
  role: string;
  provider: string;
  model: string;
  enabled: boolean;
  temperature: number;
  available: boolean;
  availability_detail: string;
  instructions: string;
  stats: { executions: number; completed: number; failed: number; tokens: number; avg_seconds: number };
}

export interface ProviderStatus { label: string; available: boolean; models: string[]; detail: string }

export type RunState =
  | 'queued' | 'preparing' | 'analysing' | 'planning' | 'implementing' | 'verifying' | 'fixing' | 'releasing'
  | 'pr_created' | 'failed' | 'requires_human' | 'cancelled';

/** What the human did with a run's pull request, read live from GitHub. */
export type PrState = 'open' | 'merged' | 'closed';

export interface RunSummary {
  id: number;
  project: string;
  issue_number: number;
  issue_title: string;
  mode: 'live' | 'simulation';
  state: RunState;
  branch: string | null;
  pr_number: number | null;
  pr_url: string | null;
  error: string | null;
  fix_attempts: number;
  tokens_total: number;
  cost_total: number;
  started_at: string;
  finished_at: string | null;
  duration_seconds: number | null;
  cancel_requested: boolean;
}

export interface Execution {
  id: number;
  agent_id: string;
  attempt: number;
  status: 'queued' | 'running' | 'completed' | 'failed' | 'requires_human';
  activity: string;
  provider: string;
  model: string;
  models_called: string[];
  simulated: boolean;
  input: Record<string, unknown>;
  output: Record<string, unknown> | null;
  error: string | null;
  prompt_tokens: number;
  completion_tokens: number;
  cost: number;
  llm_calls: number;
  started_at: string | null;
  finished_at: string | null;
}

export interface ToolCallRow {
  id: number;
  agent_id: string;
  execution_id: number | null;
  ts: string;
  tool: string;
  args: Record<string, unknown>;
  ok: boolean;
  result: string;
  duration_ms: number;
}

export interface CheckResult { command: string; passed: boolean; exit_code: number; output: string; duration_ms: number }

export interface RunDetail {
  run: RunSummary;
  context: {
    issue?: { number: number; title: string; url: string; labels: string[] };
    acceptance_file?: string | null;
    requirement?: Record<string, unknown>;
    plan?: { approach: string; files_to_change: { path: string; change: string }[]; steps: string[]; dependencies?: string[]; risks?: string[]; architecture_notes?: string };
    developer?: Record<string, unknown>;
    changed_files?: string[];
    verification?: {
      attempt: number;
      checks: Record<string, CheckResult>;
      checks_passed: boolean;
      scan: { rule: string; severity: string; file: string; line: string; blocking: boolean }[];
      blocking_findings: unknown[];
      qa: { scenarios: { criterion: string; covered_by: string; covered: boolean }[]; edge_cases?: string[]; defects: { title: string; detail: string; evidence?: string }[]; recommendation: string; notes?: string } | null;
      security: { findings: { severity: string; title: string; detail: string; file?: string; suggestion?: string }[]; recommendation: string; summary?: string; follows_conventions?: boolean; criteria_addressed?: boolean } | null;
      passed: boolean;
    };
    verification_history?: { attempt: number; checks: Record<string, boolean>; blocking: number; passed: boolean }[];
    release?: { pr_title: string; summary: string; reviewer_notes: string[] };
    pr?: { number: number; url: string; sha: string };
    branch?: string;
  };
  diff: string;
  executions: Execution[];
  events: FactoryEvent[];
  tool_calls: ToolCallRow[];
}

/** An application the factory builds: its own repository, clone and app folder. */
export interface Project {
  id: string;
  name: string;
  description: string;
  repo: string;
  app_url: string;
  app_dir: string;
  latest_run: RunSummary | null;
}

export interface ProjectReadiness {
  id: string;
  name: string;
  repo: string;
  app_url: string;
  github: Readiness['github'];
  workspace: Readiness['workspace'];
  ok: boolean;
  ready: boolean;
}

export interface Readiness {
  mode: 'live' | 'simulation';
  github: { configured: boolean; repo: string; auth: string; connected: boolean; detail: string; default_branch?: string };
  workspace: { repo_path: string; is_git_repo: boolean; app_dir: string; dependencies_installed: boolean };
  providers: Record<string, ProviderStatus>;
  agents: { id: string; name: string; provider: string; model: string; enabled: boolean; available: boolean; detail: string }[];
  projects: ProjectReadiness[];
  ready: boolean;
  limits: { max_fix_attempts: number; run_timeout_seconds: number; run_token_budget: number; developer_max_steps: number; architect_max_steps?: number; llm_max_concurrency?: number };
}
