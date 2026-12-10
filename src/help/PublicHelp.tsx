import { useMemo, useState } from 'react';
import pagesData from '../data/public-pages.json';
import copy from '../data/public-help.json';
import { ask, buildIndex, type HelpPage, type HelpResult } from './helpSearch';

/** Automated help for public visitors: quotations from public pages only, with a human route. */
export function PublicHelp() {
  const index = useMemo(() => buildIndex(pagesData.pages as HelpPage[], copy.settings), []);
  const [question, setQuestion] = useState('');
  const [results, setResults] = useState<HelpResult[] | null>(null);
  return <section className="public-help" aria-labelledby="public-help-title">
    <h2 id="public-help-title">{copy.title}</h2>
    <p>{copy.identity}</p>
    <form role="search" onSubmit={(event) => { event.preventDefault(); setResults(ask(index, question.trim(), copy.settings)); }}>
      <label htmlFor="public-help-question">{copy.label}</label>
      <div className="public-help-row">
        <input id="public-help-question" type="search" maxLength={200} required placeholder={copy.placeholder} value={question} onChange={(event) => setQuestion(event.target.value)} />
        <button className="button" disabled={!question.trim()}>{copy.ask}</button>
        {results && <button type="button" className="text-link" onClick={() => { setQuestion(''); setResults(null); }}>{copy.clear}</button>}
      </div>
    </form>
    <div aria-live="polite">
      {results && (results.length ? <div className="public-help-results"><h3>{copy.resultsTitle}</h3>{results.map((result) => <article key={`${result.path}#${result.anchor}`}>
        <p className="eyebrow">{result.page} · {result.section}</p>
        <blockquote>{result.excerpt}</blockquote>
        <a href={`${result.path}#${result.anchor}`}>{copy.open}</a>
      </article>)}</div> : <p role="status">{copy.noMatch} <a href="/contact">{copy.contact}</a></p>)}
      {results && results.length > 0 && <p className="public-help-human"><a href="/contact">{copy.contact}</a></p>}
    </div>
  </section>;
}
