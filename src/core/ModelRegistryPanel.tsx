import { useEffect, useState } from 'react';
import { appConfig } from '../config';
import copy from '../data/phase-workspace.json';
import { request } from './api';
import type { ModelRegistry, RegistryExperiment } from './phase-types';

const text = copy.modelLab;

function promotionLabel(state: string): string {
  return (text.promotion as Record<string, string>)[state] ?? state;
}

function numeric(metrics: Record<string, unknown> | null): Record<string, number> {
  return Object.fromEntries(Object.entries(metrics ?? {}).filter((entry): entry is [string, number] => typeof entry[1] === 'number' && entry[0] !== 'seconds'));
}

function Experiment({ item }: { item: RegistryExperiment }) {
  const candidate = numeric(item.candidate_metrics);
  const base = numeric(item.base_metrics);
  return <article className="model-experiment">
    <header><h3>{item.title}</h3><span className={`model-state model-state-${item.promotion}`}>{promotionLabel(item.promotion)}</span></header>
    <p>{text.base}: {item.base.repository} @ {item.base.revision.slice(0, 12)} · {item.base.licence} · {item.train_seconds === null ? text.evaluationOnly : `${text.trained} ${Math.round(item.train_seconds / 60)} min`} ({item.environment.cuda ? 'GPU' : 'CPU'})</p>
    <p>{item.promotion_reason}</p>
    <div className="phase-table-wrap" tabIndex={0} role="region" aria-label={`${item.title}: ${text.metric}`}><table><caption>{item.evaluation_split}</caption>
      <thead><tr><th scope="col">{text.metric}</th><th scope="col">{text.base}</th><th scope="col">{text.candidate}</th></tr></thead>
      <tbody>{Object.keys(candidate).map((key) => <tr key={key}><th scope="row">{key.replace(/_/g, ' ')}</th><td>{key in base ? base[key] : '—'}</td><td>{candidate[key]}</td></tr>)}</tbody>
    </table></div>
    <details><summary>{text.card}</summary>
      <h4>{text.intendedUse}</h4><p>{item.card.intended_use}</p>
      <h4>{text.data}</h4><p>{item.card.data}</p>
      <h4>{text.limits}</h4><ul>{item.card.limits.map((limit) => <li key={limit}>{limit}</li>)}</ul>
      <h4>{text.artifacts}</h4><ul className="model-hashes">{item.artifact_files.map((file) => <li key={file.path}><code>{file.path}</code> <code>{file.sha256.slice(0, 16)}…</code></li>)}</ul>
    </details>
  </article>;
}

export default function ModelRegistryPanel() {
  const [registry, setRegistry] = useState<ModelRegistry | null>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    let active = true;
    request<ModelRegistry>(appConfig.core.phasePaths.modelRegistry).then((value) => { if (active) setRegistry(value); }).catch(() => { if (active) setFailed(true); });
    return () => { active = false; };
  }, []);
  if (failed) return <section className="phase-card" aria-labelledby="model-lab-title"><h2 id="model-lab-title">{text.title}</h2><p role="alert">{text.unavailable}</p></section>;
  if (!registry) return <section className="phase-card" aria-busy="true"><p>{text.loading}</p></section>;
  const dataset = registry.datasets[0];
  const clean = Object.values(dataset.leakage).every((count) => count === 0);
  const templates = dataset.template_overlap ?? {};
  const overlap = 'decisions_test_templates' in templates ? { shared: templates.decisions_test_templates_also_in_train ?? 0, total: templates.decisions_test_templates } : null;
  return <section className="phase-card" aria-labelledby="model-lab-title">
    <h2 id="model-lab-title">{text.title}</h2>
    <p>{text.boundary}</p>
    <p><strong>{text.production}:</strong> {registry.production.retrieval}{registry.production.embedding_model ? ` · ${registry.production.embedding_model}` : ''} · {registry.production.answering}</p>
    <h3>{text.dataset}: {dataset.id}</h3>
    <p>{dataset.labels}</p>
    <div className="phase-table-wrap" tabIndex={0} role="region" aria-label={text.splits}><table><caption>{text.splits}</caption>
      <thead><tr><th scope="col">{text.split}</th><th scope="col">{text.rows}</th></tr></thead>
      <tbody>{Object.entries(dataset.splits).map(([name, split]) => <tr key={name}><th scope="row">{name}</th><td>{split.rows}</td></tr>)}</tbody>
    </table></div>
    <p>{text.leakage}: {clean ? text.noLeakage : JSON.stringify(dataset.leakage)}</p>
    {overlap ? <p>{text.templateOverlap.replace('{shared}', String(overlap.shared)).replace('{total}', String(overlap.total))}</p> : null}
    <h3>{text.experiments}</h3>
    {registry.experiments.length ? <div className="phase-records">{registry.experiments.map((item) => <Experiment key={item.id} item={item} />)}</div> : <p className="core-empty">{text.none}</p>}
    {registry.not_run?.length ? <><h3>{text.notRun}</h3><ul>{registry.not_run.map((item) => <li key={item}>{item}</li>)}</ul></> : null}
    <h3>{text.deferred}</h3>
    <ul>{registry.deferred.map((item) => <li key={item}>{item}</li>)}</ul>
  </section>;
}
