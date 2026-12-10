import { useState } from 'react';
import { appConfig } from '../config';
import copy from '../data/phase-workspace.json';
import { CoreError, post } from './api';
import type { CoreProduct } from './types';
import type { RecommendationResult } from './phase-types';

type Run = (action: () => Promise<void>) => void;
const text = copy.recommendations;

export default function RecommendationsPanel({ products, busy, run }: { products: CoreProduct[]; busy: boolean; run: Run }) {
  const [query, setQuery] = useState('');
  const [category, setCategory] = useState('');
  const [required, setRequired] = useState('');
  const [result, setResult] = useState<RecommendationResult | null>(null);
  const [unavailable, setUnavailable] = useState(false);
  const categories = [...new Set(products.map((item) => item.category).filter(Boolean))].sort();
  const submit = () => run(async () => {
    try {
      const terms = required.split(',').map((term) => term.trim()).filter(Boolean).slice(0, 5);
      setResult(await post<RecommendationResult>(appConfig.core.phasePaths.recommendations, { query, category: category || null, required_terms: terms, limit: 5 }));
      setUnavailable(false);
    } catch (error) {
      if (error instanceof CoreError && error.status === 503) { setUnavailable(true); setResult(null); return; }
      throw error;
    }
  });
  return <section className="phase-card" aria-labelledby="recommendations-title">
    <h2 id="recommendations-title">{text.title}</h2>
    <p>{text.boundary}</p>
    <form onSubmit={(event) => { event.preventDefault(); submit(); }}>
      <label>{text.query}<input required minLength={2} maxLength={500} value={query} onChange={(event) => setQuery(event.target.value)} /></label>
      <div className="phase-grid">
        <label>{text.category}<select value={category} onChange={(event) => setCategory(event.target.value)}><option value="">{text.anyCategory}</option>{categories.map((item) => <option key={item} value={item}>{item}</option>)}</select></label>
        <label>{text.required}<input value={required} maxLength={200} aria-describedby="recommendations-required-hint" onChange={(event) => setRequired(event.target.value)} /><small id="recommendations-required-hint">{text.requiredHint}</small></label>
      </div>
      <button className="button" disabled={busy || query.trim().length < 2}>{text.submit}</button>
    </form>
    {unavailable && <p role="status">{text.unavailable}</p>}
    {result && <div aria-live="polite">
      <p role="status">{result.results.length ? `${result.results.length} ${text.found} · ${result.method}` : text.none}</p>
      {Object.entries(result.excluded).some(([, count]) => count > 0) && <p>{text.excluded}: {Object.entries(result.excluded).filter(([, count]) => count > 0).map(([reason, count]) => `${(text.reasons as Record<string, string>)[reason] ?? reason} ${count}`).join(' · ')}</p>}
      <ol className="phase-records">{result.results.map((item) => <li key={item.product_id}><article>
        <h3>{item.name ?? item.product_id}</h3>
        <p>{item.category} · {text.relevance} {item.relevance} ({text.lexical} {item.parts.lexical}{result.method === 'hybrid' ? `, ${text.dense} ${item.parts.dense}` : ''})</p>
        {Object.keys(item.constraints).length > 0 && <p>{text.constraints}: {Object.entries(item.constraints).map(([term, ok]) => `${term} ${ok ? '✓' : '✗'}`).join(' · ')}</p>}
        <h4>{text.because}</h4>
        <ul>{item.explanation.map((cite) => <li key={cite.passage_id}><blockquote><p>{cite.text}</p><cite>{cite.source_name} · {cite.source_version}{cite.page ? ` · ${text.page} ${cite.page}` : ''} · {text.matched}: {cite.matched_terms.join(', ')}</cite></blockquote></li>)}</ul>
      </article></li>)}</ol>
    </div>}
  </section>;
}
