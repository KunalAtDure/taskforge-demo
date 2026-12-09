import { Check, Cpu, Pencil, X } from 'lucide-react';
import { useState } from 'react';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Card } from '@/components/ui/card';
import { ErrorNote, PageHeader, Spinner } from '@/components/ui/feedback';
import { Field, Input, Select } from '@/components/ui/form';
import { AGENT_META, PROVIDER_LABEL } from '@/features/factory/agentMeta';
import { useApi } from '@/hooks/useApi';
import { formatDuration, formatTokens } from '@/lib/utils';
import { api } from '@/services/api';
import type { Agent, ProviderStatus } from '@/services/types';

function AgentRow({ agent, providers, onSaved }: { agent: Agent; providers: Record<string, ProviderStatus>; onSaved: () => void }) {
  const [editing, setEditing] = useState(false);
  const [provider, setProvider] = useState(agent.provider);
  const [model, setModel] = useState(agent.model);
  const [error, setError] = useState<string | null>(null);
  const meta = AGENT_META[agent.id];
  const Icon = meta.icon;

  const save = async (patch: Partial<Agent>) => {
    setError(null);
    try {
      await api.updateAgent(agent.id, patch);
      setEditing(false);
      onSaved();
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  };

  return (
    <Card className="p-5">
      <div className="flex items-start justify-between gap-4">
        <div className="flex min-w-0 items-start gap-3">
          <div className="grid h-10 w-10 shrink-0 place-items-center rounded-xl" style={{ background: meta.soft, color: meta.color }}><Icon size={19} /></div>
          <div className="min-w-0">
            <div className="flex items-center gap-2"><span className="text-[15px] font-semibold">{agent.name}</span>{!agent.enabled && <Badge>disabled</Badge>}</div>
            <p className="text-[13px] text-ink-soft">{agent.role}</p>
          </div>
        </div>
        <label className="flex shrink-0 items-center gap-2 text-[13px] text-ink-soft">
          <input type="checkbox" checked={agent.enabled} onChange={(e) => save({ enabled: e.target.checked })} /> Enabled
        </label>
      </div>

      <div className="mt-4 space-y-3">
        <div className="rounded-xl border border-line p-3">
          {!editing ? (
            <div className="flex items-center justify-between gap-3">
              <div className="min-w-0">
                <div className="text-[12px] text-ink-faint">Model assignment</div>
                <div className="mt-0.5 flex min-w-0 items-center gap-2 font-mono text-[13px]"><Cpu size={14} className="shrink-0 text-ink-faint" /><span className="truncate" title={`${PROVIDER_LABEL[agent.provider]} · ${agent.model}`}>{PROVIDER_LABEL[agent.provider]} · {agent.model}</span></div>
                <div className={`mt-1 text-[12px] ${agent.available ? 'text-success' : 'text-danger'}`}>{agent.available ? 'Available' : agent.availability_detail}</div>
              </div>
              <Button variant="secondary" size="sm" className="shrink-0" onClick={() => setEditing(true)}><Pencil size={13} /> Change</Button>
            </div>
          ) : (
            <div className="grid grid-cols-[140px_1fr_auto] items-end gap-2">
              <Field label="Provider">
                <Select value={provider} onChange={(e) => setProvider(e.target.value)}>
                  {Object.entries(providers).map(([id, p]) => <option key={id} value={id}>{p.label}{p.available ? '' : ' (not configured)'}</option>)}
                </Select>
              </Field>
              <Field label="Model">
                <Input list={`models-${agent.id}`} value={model} onChange={(e) => setModel(e.target.value)} />
                <datalist id={`models-${agent.id}`}>{(providers[provider]?.models ?? []).map((m) => <option key={m} value={m} />)}</datalist>
              </Field>
              <div className="flex gap-1">
                <Button size="icon" onClick={() => save({ provider, model })} aria-label="Save"><Check size={15} /></Button>
                <Button size="icon" variant="ghost" onClick={() => { setEditing(false); setProvider(agent.provider); setModel(agent.model); }} aria-label="Cancel"><X size={15} /></Button>
              </div>
            </div>
          )}
          {error && <ErrorNote className="mt-2">{error}</ErrorNote>}
        </div>
        <div className="grid grid-cols-3 gap-2">
          {[
            [String(agent.stats.executions), agent.stats.executions === 1 ? 'execution' : 'executions'],
            [agent.stats.executions ? formatDuration(agent.stats.avg_seconds) : '–', 'avg. time'],
            [formatTokens(agent.stats.tokens), 'tokens'],
          ].map(([value, label]) => (
            <div key={label} className="flex min-w-0 items-baseline gap-1.5 rounded-xl bg-canvas px-3 py-2">
              <span className="text-[16px] font-semibold">{value}</span><span className="truncate text-[12px] text-ink-faint">{label}</span>
            </div>
          ))}
        </div>
      </div>
      <details className="mt-3">
        <summary className="cursor-pointer text-[12.5px] font-medium text-ink-soft">Instructions</summary>
        <p className="mt-2 rounded-xl bg-canvas p-3 text-[12.5px] leading-relaxed text-ink-soft">{agent.instructions}</p>
      </details>
    </Card>
  );
}

export function AgentsPage() {
  const { data, error, loading, reload } = useApi(api.agents, []);
  return (
    <div>
      <PageHeader title="Agent Registry" description="Six agents, each with its own responsibility, instructions and model. Changes apply to the next run." />
      {error && <ErrorNote className="mb-4">{error}</ErrorNote>}
      {loading && !data && <Spinner />}
      {data && (
        <>
          <div className="mb-5 flex flex-wrap gap-2">
            {Object.entries(data.providers).map(([id, p]) => (
              <Badge key={id} tone={p.available ? 'green' : 'neutral'}>{p.label}: {p.available ? (id === 'ollama' ? `${p.models.length} models ${p.label.includes('Cloud') ? 'available' : 'pulled'}` : 'key set') : 'not configured'}</Badge>
            ))}
          </div>
          <div className="grid gap-4 xl:grid-cols-2">
            {data.agents.map((a) => <AgentRow key={`${a.id}-${a.provider}-${a.model}-${a.enabled}`} agent={a} providers={data.providers} onSaved={reload} />)}
          </div>
        </>
      )}
    </div>
  );
}
