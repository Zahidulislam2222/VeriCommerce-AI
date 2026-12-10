import { useState } from 'react';
import { appConfig } from '../config';
import copy from '../data/core.json';
import { post } from './api';

async function digest(text: string): Promise<string> {
  const bytes = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(text));
  return Array.from(new Uint8Array(bytes), (value) => value.toString(16).padStart(2, '0')).join('');
}

/** Rating for one shown answer. Only the rating, a closed reason and a fingerprint leave the browser. */
export function AnswerFeedback({ answer, method }: { answer: string; method: string }) {
  const [negative, setNegative] = useState(false);
  const [reason, setReason] = useState(copy.assistant.reasons[0].id);
  const [state, setState] = useState<'idle' | 'sending' | 'sent' | 'failed'>('idle');
  const [failure, setFailure] = useState('');
  const send = async (rating: 1 | -1, chosen: string) => {
    setState('sending');
    try {
      await post(`${appConfig.core.paths.answers}/feedback`, { rating, reason: chosen, answer_sha256: await digest(answer), method });
      setState('sent');
    } catch (error) {
      setFailure(error instanceof Error ? error.message : copy.errors.request); setState('failed');
    }
  };
  if (state === 'sent') return <p role="status">{copy.assistant.feedbackThanks}</p>;
  return <div className="core-answer-feedback" role="group" aria-label={copy.assistant.feedbackTitle}>
    <p>{copy.assistant.feedbackTitle}</p>
    <div className="core-assistant-actions">
      <button type="button" className="button button-outline" disabled={state === 'sending'} onClick={() => void send(1, 'helpful')}>{copy.assistant.helpful}</button>
      <button type="button" className="button button-outline" aria-expanded={negative} disabled={state === 'sending'} onClick={() => setNegative(!negative)}>{copy.assistant.notHelpful}</button>
    </div>
    {negative && <form onSubmit={(event) => { event.preventDefault(); void send(-1, reason); }}>
      <label>{copy.assistant.reasonLabel}<select value={reason} onChange={(event) => setReason(event.target.value)}>{copy.assistant.reasons.map((item) => <option key={item.id} value={item.id}>{item.label}</option>)}</select></label>
      <button className="button" disabled={state === 'sending'}>{copy.assistant.sendFeedback}</button>
    </form>}
    {state === 'failed' && <p role="alert">{failure}</p>}
  </div>;
}
