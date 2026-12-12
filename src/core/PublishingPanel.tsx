import { useEffect, useState } from 'react';
import { appConfig } from '../config';
import copy from '../data/phase-workspace.json';
import { post, postOnce, request } from './api';
import type { CoreDraft, Evidence } from './types';
import type { AccountState, Publication, PublishingStatus } from './phase-types';

type Run = (action: () => Promise<void>) => void;
type Preview = { publication: Publication; binding: string; citations: Evidence[]; unchanged: boolean };

const text = copy.publishing;

function statusLabel(status: string): string {
  return (text.statuses as Record<string, string>)[status] ?? status;
}

/** Visible text of stored HTML, rendered as plain text so store markup is never interpreted. */
/** Elements that start a new line in the store's rendering, so the review keeps those breaks. */
const BLOCKS = 'p,div,li,ul,ol,h1,h2,h3,h4,h5,h6,blockquote,pre,tr,table';

/** Store markup as the plain text shoppers read: line breaks and paragraphs kept, markup and links dropped. */
function visible(html: string): string {
  const document = new DOMParser().parseFromString(html, 'text/html');
  document.body.querySelectorAll('br').forEach((element) => element.replaceWith('\n'));
  document.body.querySelectorAll(BLOCKS).forEach((element) => element.append('\n\n'));
  return (document.body.textContent ?? '').replace(/[ \t]+\n/g, '\n').replace(/\n{3,}/g, '\n\n').trim();
}

/** Count of non-text content (images, links, embeds, tables) that replacing the description would remove. */
function richContent(html: string): number {
  return new DOMParser().parseFromString(html, 'text/html').body.querySelectorAll('img,a,iframe,video,audio,table,svg,object,embed').length;
}

function useCountdown(until: string | null): number {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    if (!until) return undefined;
    const timer = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, [until]);
  return until ? Math.max(0, Math.round((new Date(until).getTime() - now) / 1000)) : 0;
}

export default function PublishingPanel({ drafts, account, busy, run, refresh }: { drafts: CoreDraft[]; account: AccountState; busy: boolean; run: Run; refresh: () => Promise<void> }) {
  const [state, setState] = useState<PublishingStatus | null>(null);
  const [loadError, setLoadError] = useState('');
  const [draft, setDraft] = useState('');
  const [preview, setPreview] = useState<Preview | null>(null);
  const [notice, setNotice] = useState('');
  const path = appConfig.core.phasePaths.publishing;
  const canApprove = account.authenticated && account.capabilities.includes('approve');
  const canImport = account.authenticated && account.capabilities.includes('shopify');
  const approved = drafts.filter((item) => item.status === 'approved');
  const remaining = useCountdown(preview?.publication.expires_at ?? null);
  const load = async () => { setLoadError(''); setState(await request<PublishingStatus>(path)); };
  useEffect(() => {
    if (!account.authenticated) return undefined;
    let active = true;
    void request<PublishingStatus>(path).then((data) => { if (active) setState(data); })
      .catch((caught: unknown) => { if (active) setLoadError(caught instanceof Error ? caught.message : copy.common.error); });
    return () => { active = false; };
  }, [account.authenticated, path]);
  if (!account.authenticated) return <section className="phase-card"><h2>{text.title}</h2><p>{text.signin}</p></section>;
  const act = (action: () => Promise<void>) => run(async () => { setNotice(''); await action(); await load(); });
  return <div className="phase-stack">
    <section className="phase-card">
      <h2>{text.title}</h2><p>{text.boundary}</p>
      <button className="button button-outline" disabled={busy} onClick={() => run(load)}>{copy.common.refresh}</button>
      {!state && !loadError && <p role="status">{copy.common.loading}</p>}{loadError && <p role="alert">{loadError}</p>}
      {state && <>
        <p role="status">{!state.enabled ? text.disabled : state.paused ? text.paused : state.target ? `${state.target.shop} · ${state.target.products} ${text.products}` : text.notImported}</p>
        {state.enabled && <button className="button" disabled={busy || !canImport} onClick={() => act(async () => { await post(`${path}/import`, {}); await refresh(); })}>{state.target ? text.reimport : text.import}</button>}
        {state.enabled && !canImport && <p>{text.ownerImport}</p>}
      </>}
    </section>
    {state?.enabled && state.target && <section className="phase-card">
      <h2>{text.previewTitle}</h2><p>{text.previewNote}</p>
      <form onSubmit={(event) => { event.preventDefault(); act(async () => { setPreview(await post<Preview>(`${path}/previews`, { draft_id: draft })); }); }}>
        <label>{text.draft}<select required disabled={busy || !canApprove} value={draft} onChange={(event) => { setDraft(event.target.value); setPreview(null); }}><option value="">{copy.common.select}</option>{approved.map((item) => <option key={item.id} value={item.id}>{item.product_name} · {item.id.slice(0, 8)}</option>)}</select></label>
        <button className="button" disabled={busy || !draft || !canApprove}>{text.preview}</button>
      </form>
      <p>{text.variantNote}</p>
      {!approved.length && <p>{text.noApproved}</p>}
      {!canApprove && <p>{text.approverOnly}</p>}
      {preview && <div className="phase-stack" aria-live="polite">
        <div className="phase-diff"><article><h3>{text.before}</h3><pre>{visible(preview.publication.before_value) || text.empty}</pre></article><article><h3>{text.after}</h3><pre>{visible(preview.publication.target_value)}</pre></article></div>
        {richContent(preview.publication.before_value) > 0 && <p role="alert">{text.richWarning}</p>}
        <details><summary>{text.markup}</summary><pre className="phase-markup">{preview.publication.before_value}</pre><pre className="phase-markup">{preview.publication.target_value}</pre></details>
        {preview.unchanged && <p>{text.unchanged}</p>}
        <h3>{text.sources}</h3><ul>{preview.citations.map((item) => <li key={item.passage_id}>{item.source_name} · {item.source_version} · {item.page}</li>)}</ul>
        <p role="timer" aria-live="off">{remaining > 0 ? `${text.expiresIn} ${Math.floor(remaining / 60)}:${String(remaining % 60).padStart(2, '0')}` : text.expired}</p>
        <p>{text.claimsNote}</p>
        <div className="phase-actions">
          <button className="button" disabled={busy || remaining <= 0 || !!state.paused || preview.unchanged} onClick={() => act(async () => { await postOnce(`${path}/${preview.publication.id}/confirm`, { binding: preview.binding }); setPreview(null); setNotice(text.queued); })}>{text.confirm}</button>
          <button className="button button-outline" disabled={busy} onClick={() => act(async () => { await post(`${path}/${preview.publication.id}/cancel`, {}); setPreview(null); })}>{text.discard}</button>
        </div>
      </div>}
      {notice && <p role="status">{notice}</p>}
    </section>}
    {state && state.publications.length > 0 && <section className="phase-card">
      <h2>{text.historyTitle}</h2>
      <div className="phase-records">{state.publications.map((item) => <article key={item.id}>
        <strong>{statusLabel(item.status)}</strong>
        <p>{item.product_id} · {item.field} · {new Date(item.created_at).toLocaleString()}</p>
        {item.error && <p role={['conflict', 'unknown', 'reversal_conflict', 'failed', 'reversal_failed'].includes(item.status) ? 'alert' : undefined}>{item.error}</p>}
        {(item.status === 'conflict' || item.status === 'reversal_conflict' || item.status === 'unknown') && <p>{text.reconcile}</p>}
        <div className="phase-actions">
          {item.status === 'queued' && <button className="button button-outline" disabled={busy || !canApprove} onClick={() => act(async () => { await post(`${path}/${item.id}/cancel`, {}); })}>{text.cancel}</button>}
          {['succeeded', 'reversal_failed', 'reversal_conflict'].includes(item.status) && <button className="button button-outline" disabled={busy || !canApprove || !!state.paused} onClick={() => act(async () => { await postOnce(`${path}/${item.id}/reverse`, {}); })}>{text.reverse}</button>}
        </div>
      </article>)}</div>
    </section>}
  </div>;
}
