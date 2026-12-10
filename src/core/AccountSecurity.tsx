import { useState } from 'react';
import { appConfig } from '../config';
import copy from '../data/phase-workspace.json';
import { post, request } from './api';
import type { AccountState } from './phase-types';

type Run = (action: () => Promise<void>) => void;
type Enrolment = { secret: string; uri: string };
// A six-digit authenticator code, or (where allowed) a single-use recovery code xxxxx-xxxxx.
const codePattern = /^[0-9]{6}$/;
const recoveryPattern = /^[a-z2-9]{5}-[a-z2-9]{5}$/;

function CodeForm({ label, busy, onCode, recovery = false }: { label: string; busy: boolean; onCode: (code: string) => void; recovery?: boolean }) {
  const [code, setCode] = useState('');
  const value = code.trim().toLowerCase();
  const valid = codePattern.test(value) || (recovery && recoveryPattern.test(value));
  return <form onSubmit={(event) => { event.preventDefault(); setCode(''); onCode(value); }}>
    <label>{recovery ? copy.account.codeOrRecovery : copy.account.code}<input inputMode={recovery ? 'text' : 'numeric'} autoComplete="one-time-code" required maxLength={recovery ? 16 : 6} value={code} onChange={(event) => setCode(recovery ? event.target.value : event.target.value.replace(/\D/g, ''))} /></label>
    <button className="button" disabled={busy || !valid}>{label}</button>
  </form>;
}

/** Second-factor step shown when a password was accepted but the code is still required. */
export function PendingSecondFactor({ busy, run, onIdentityChange }: { busy: boolean; run: Run; onIdentityChange: (action: () => Promise<unknown>) => Promise<void> }) {
  const auth = appConfig.core.phasePaths.auth;
  return <section className="phase-card"><h2>{copy.account.mfaPendingTitle}</h2><p>{copy.account.mfaPendingNote}</p>
    <CodeForm recovery label={copy.account.verifyCode} busy={busy} onCode={(code) => run(async () => { await onIdentityChange(() => post(`${auth}/mfa/verify`, { code })); })} />
    <button className="text-link" disabled={busy} onClick={() => run(async () => { await onIdentityChange(() => post(`${auth}/logout`, {})); })}>{copy.account.logout}</button>
  </section>;
}

/** Recovery codes are held by the workspace, so identity refreshes and view switches keep them on screen. */
export function AccountSecurity({ account, busy, run, onIdentityChange, recoveryCodes, onRecoveryCodes }: { account: AccountState; busy: boolean; run: Run; onIdentityChange: (action: () => Promise<unknown>) => Promise<void>; recoveryCodes: string[] | null; onRecoveryCodes: (codes: string[] | null) => void }) {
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
    {recoveryCodes && <div className="phase-stack"><p role="status">{mfa.enabled ? copy.account.mfaEnabled : ''}</p><h3>{copy.account.recoveryTitle}</h3><p>{copy.account.recoveryNote}</p>
      <ul className="phase-secret" aria-label={copy.account.recoveryTitle}>{recoveryCodes.map((item) => <li key={item}><code>{item}</code></li>)}</ul>
      <button className="button button-outline" disabled={busy} onClick={() => onRecoveryCodes(null)}>{copy.account.recoverySaved}</button></div>}
    {!mfa.enabled && !enrolment && !recoveryCodes && <form onSubmit={(event) => { event.preventDefault(); run(async () => { const secret = password; setPassword(''); setEnrolment(await post<Enrolment>(`${auth}/mfa/enroll`, { password: secret })); }); }}>
      <label>{copy.account.mfaPassword}<input type="password" autoComplete="current-password" required maxLength={appConfig.core.passwordMaxLength} value={password} onChange={(event) => setPassword(event.target.value)} /></label>
      <button className="button" disabled={busy || !password}>{copy.account.mfaStart}</button>
    </form>}
    {!mfa.enabled && enrolment && <div className="phase-stack"><h3>{copy.account.mfaSecretTitle}</h3><p>{copy.account.mfaSecretNote}</p>
      <code className="phase-secret" aria-label={copy.account.mfaSecretTitle}>{enrolment.secret.replace(/(.{4})/g, '$1 ').trim()}</code>
      <a href={enrolment.uri}>{copy.account.mfaOpenLink}</a>
      <CodeForm label={copy.account.mfaActivate} busy={busy} onCode={(code) => run(async () => {
        // Activate first: a mistyped code must leave this enrolment (and the authenticator entry) usable.
        const result = await post<{ recovery_codes: string[] }>(`${auth}/mfa/activate`, { code });
        // The identity refresh clears codes as it starts, so they are set inside its action.
        await onIdentityChange(async () => { onRecoveryCodes(result.recovery_codes); });
      })} />
    </div>}
    {mfa.enabled && !mfa.recent && <CodeForm recovery label={copy.account.verifyCode} busy={busy} onCode={(code) => refresh(() => post(`${auth}/mfa/verify`, { code }), copy.account.mfaConfirmed)} />}
    {mfa.enabled && !recoveryCodes && <details><summary>{copy.account.recoveryRenew}</summary><p>{copy.account.recoveryRenewNote}</p><CodeForm recovery label={copy.account.recoveryRenew} busy={busy} onCode={(code) => run(async () => { onRecoveryCodes((await post<{ recovery_codes: string[] }>(`${auth}/mfa/recovery-codes`, { code })).recovery_codes); })} /></details>}
    {mfa.enabled && <details><summary>{copy.account.mfaDisable}</summary><CodeForm recovery label={copy.account.mfaDisable} busy={busy} onCode={(code) => refresh(() => post(`${auth}/mfa/disable`, { code }), copy.account.mfaDisabled)} /></details>}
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
