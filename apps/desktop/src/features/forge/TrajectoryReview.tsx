import React, { useState } from 'react';
import { api } from '../../services/api';
import { Card } from '../../components/ui/Card';
import { Badge } from '../../components/ui/Badge';
import { Button } from '../../components/ui/Button';

export function TrajectoryReview({ trajectory: t, onReviewed }: { trajectory: any; onReviewed: (value: any) => void }) {
  const [evidence, setEvidence] = useState(t.outcome_evidence || '');
  const [consent, setConsent] = useState(false);
  const [busy, setBusy] = useState(false);
  const [feedback, setFeedback] = useState('');
  const review = async (status: string, approve: boolean) => {
    setBusy(true);
    setFeedback('');
    try {
      const result = await api.reviewForgeTrajectory(t.id, {
        status, training_approved: approve, consent_eligible: consent,
        outcome_evidence: evidence.trim()
      });
      if (!result?.trajectory) throw new Error('The review was not saved.');
      onReviewed(result.trajectory);
      setFeedback(result.trajectory.training_eligible ? 'Approved for dataset curation. Training has not started.' : 'Review saved. This example is excluded from training.');
    } catch (error: any) {
      setFeedback(error.message || 'Unable to save review.');
    } finally {
      setBusy(false);
    }
  };
  const show = (value: unknown) => JSON.stringify(value, null, 2) ?? 'Not recorded';
  return <Card className="p-4 space-y-3 text-[12px]">
    <div className="flex flex-wrap items-center justify-between gap-2">
      <span className="font-mono">{t.id}</span>
      <div className="flex flex-wrap gap-2">
        <Badge variant={t.status === 'REJECTED' ? 'error' : t.verification_passed ? 'success' : 'warning'}>{t.status || 'UNVERIFIED'}</Badge>
        <Badge variant={t.training_eligible ? 'success' : 'neutral'}>{t.training_eligible ? 'Training eligible' : 'Excluded from training'}</Badge>
      </div>
    </div>
    <p className="font-medium whitespace-pre-wrap">{t.objective || 'No objective recorded'}</p>
    <p className="text-[var(--text-secondary)]">Source: {t.provenance || 'unknown'} · Model: {t.model_identity || 'unknown'} · Steps: {t.steps?.length || 0}</p>
    {t.reviewed_at && <p className="text-[var(--text-muted)]">Reviewed {new Date(t.reviewed_at * 1000).toLocaleString()}</p>}
    <details>
      <summary className="cursor-pointer font-medium">Inspect execution and teacher evidence</summary>
      <div className="space-y-3 mt-3">
        {(t.steps || []).map((step: any, index: number) => <div key={step.step_id || index} className="p-3 rounded border border-[var(--border-subtle)] space-y-1">
          <p>{index + 1}. {step.tool_name || step.action} — {step.success === true ? 'Succeeded' : step.success === false ? 'Failed' : 'Success not recorded'}</p>
          {step.error_code && <p>{step.error_code}</p>}
          <pre className="whitespace-pre-wrap break-all max-h-60 overflow-auto">{show({ arguments: step.parameters, output: step.output, evidence: step.verification_evidence })}</pre>
        </div>)}
        {!(t.steps || []).length && <p>No execution steps recorded.</p>}
        <p className="font-medium">Teacher consultations</p>
        <pre className="whitespace-pre-wrap break-all max-h-60 overflow-auto">{t.teacher_consultations?.length ? show(t.teacher_consultations) : 'No consultation recorded. A teacher reply alone does not verify the outcome.'}</pre>
      </div>
    </details>
    {!!t.exclusion_reasons?.length && <ul className="list-disc pl-5 text-[var(--text-secondary)]">{t.exclusion_reasons.map((reason: string) => <li key={reason}>{reason}</li>)}</ul>}
    <label className="block space-y-1">
      <span>Observed outcome evidence</span>
      <textarea aria-label={`Outcome evidence for ${t.id}`} value={evidence} onChange={e => setEvidence(e.target.value)} disabled={busy} rows={3} className="w-full p-2 rounded border border-[var(--border-subtle)] bg-[var(--bg-surface)]" placeholder="Describe the artifact or test you independently checked and its observed result." />
    </label>
    <label className="flex gap-2 items-start">
      <input type="checkbox" checked={consent} disabled={busy} onChange={e => setConsent(e.target.checked)} />
      <span>I permit this example to be used for local model training.</span>
    </label>
    <div className="flex flex-wrap gap-2">
      <Button size="sm" disabled={busy || !evidence.trim()} onClick={() => review('VERIFIED_SUCCESS', false)}>Save without training approval</Button>
      <Button size="sm" disabled={busy || !evidence.trim() || !consent} onClick={() => review('VERIFIED_SUCCESS', true)}>Approve for training</Button>
      <Button size="sm" disabled={busy} onClick={() => review('REJECTED', false)}>Reject</Button>
    </div>
    <p role="status" className="text-[var(--text-secondary)]">{busy ? 'Saving review…' : feedback}</p>
  </Card>;
}
