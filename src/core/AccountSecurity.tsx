import { useState } from 'react';
import { appConfig } from '../config';
import copy from '../data/phase-workspace.json';
import { post, request } from './api';
import type { AccountState } from './phase-types';

type Run = (action: () => Promise<void>) => void;
type Enrolment = { secret: string; uri: string };
const codePattern = '[0-9]{6}';

function CodeForm({ label, busy, onCode }: { label: string; busy: boolean; onCode: (code: string) => void }) {
  const [code, setCode] = useState('');
  return <form onSubmit={(event) => { event.preventDefault(); const value = code; setCode(''); onCode(value); }}>
    <label>{copy.account.code}<input inputMode="numeric" autoComplete="one-time-code" required pattern={codePattern} maxLength={6} value={code} onChange={(event) => setCode(event.target.value.replace(/\D/g, ''))} /></label>
    <button className="button" disabled={busy || code.length !== 6}>{label}</button>
  </form>;
}

/** Second-factor step shown when a password was accepted but the code is still required. */
export function PendingSecondFactor({ busy, run, onIdentityChange }: { busy: boolean; run: Run; onIdentityChange: (action: () => Promise<unknown>) => Promise<void> }) {
  const auth = appConfig.core.phasePaths.auth;
  return <section className="phase-card"><h2>{copy.account.mfaPendingTitle}</h2><p>{copy.account.mfaPendingNote}</p>
    <CodeForm label={copy.account.verifyCode} busy={busy} onCode={(code) => run(async () => { await onIdentityChange(() => post(`${auth}/mfa/verify`, { code })); })} />
    <button className="text-link" disabled={busy} onClick={() => run(async () => { await onIdentityChange(() => post(`${auth}/logout`, {})); })}>{copy.account.logout}</button>
  </section>;
}

export function AccountSecurity({ account, busy, run, onIdentityChange }: { account: AccountState; busy: boolean; run: Run; onIdentityChange: (action: () => Promise<unknown>) => Promise<void> }) {
  const [password, setPassword] = useState('');
  const [enrolment, setEnrolment] = useState<Enrolment | null>(null);
  const [message, setMessage] = useState('');
  const [deletePassword, setDeletePassword] = useState('');
  const [confirmation, setConfirmation] = useState('');
  const auth = appConfig.core.phasePaths.auth;
  const mfa = account.mfa ?? { enabled: false, recent: false };
  const refresh = (action: () => Promise<unknown>, done: string) => run(async () => { await onIdentityChange(action); setMessage(done); });
  return <section className="phase-card"><h2>{copy.account.securityTitle}</h2>
    <p>{copy.account.emailState}: {account.email_verified ? copy.account.emailConfirmed : copy.account.emailUnconfirmed}</p>
    <p>{mfa.enabled ? `${copy.account.mfaOn} ${mfa.recent ? copy.account.mfaRecent : copy.account.mfaStale}` : copy.account.mfaOff}</p>
    {message && <p role="status">{message}</p>}
    {!mfa.enabled && !enrolment && <form onSubmit={(event) => { event.preventDefault(); run(async () => { const secret = password; setPassword(''); setEnrolment(await post<Enrolment>(`${auth}/mfa/enroll`, { password: secret })); }); }}>
      <label>{copy.account.mfaPassword}<input type="password" autoComplete="current-password" required maxLength={appConfig.core.passwordMaxLength} value={password} onChange={(event) => setPassword(event.target.value)} /></label>
      <button className="button" disabled={busy || !password}>{copy.account.mfaStart}</button>
    </form>}
    {!mfa.enabled && enrolment && <div className="phase-stack"><h3>{copy.account.mfaSecretTitle}</h3><p>{copy.account.mfaSecretNote}</p>
      <code className="phase-secret" aria-label={copy.account.mfaSecretTitle}>{enrolment.secret.replace(/(.{4})/g, '$1 ').trim()}</code>
      <a href={enrolment.uri}>{copy.account.mfaOpenLink}</a>
      <CodeForm label={copy.account.mfaActivate} busy={busy} onCode={(code) => refresh(async () => { const result = await post(`${auth}/mfa/activate`, { code }); setEnrolment(null); return result; }, copy.account.mfaEnabled)} />
    </div>}
    {mfa.enabled && !mfa.recent && <CodeForm label={copy.account.verifyCode} busy={busy} onCode={(code) => refresh(() => post(`${auth}/mfa/verify`, { code }), copy.account.mfaConfirmed)} />}
    {mfa.enabled && <details><summary>{copy.account.mfaDisable}</summary><CodeForm label={copy.account.mfaDisable} busy={busy} onCode={(code) => refresh(() => post(`${auth}/mfa/disable`, { code }), copy.account.mfaDisabled)} /></details>}
    <h3>{copy.account.dataTitle}</h3><p>{copy.account.dataNote}</p>
    <button className="button button-outline" disabled={busy} onClick={() => run(async () => {
      const data = await request(`${auth}/account/export`);
      const href = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' }));
      const link = document.createElement('a'); link.href = href; link.download = copy.account.exportFilename; link.click(); URL.revokeObjectURL(href);
    })}>{copy.account.export}</button>
    <form onSubmit={(event) => { event.preventDefault(); run(async () => { const secret = deletePassword; setDeletePassword(''); setConfirmation(''); await onIdentityChange(() => request(`${auth}/account`, { method: 'DELETE', body: JSON.stringify({ password: secret, confirm: 'DELETE' }) })); }); }}>
      <label>{copy.account.mfaPassword}<input type="password" autoComplete="current-password" required maxLength={appConfig.core.passwordMaxLength} value={deletePassword} onChange={(event) => setDeletePassword(event.target.value)} /></label>
      <label>{copy.account.deleteLabel}<input required pattern="DELETE" value={confirmation} onChange={(event) => setConfirmation(event.target.value)} autoComplete="off" /></label>
      <button className="button button-outline" disabled={busy || confirmation !== 'DELETE' || !deletePassword}>{copy.account.deleteAccount}</button>
    </form>
  </section>;
}
