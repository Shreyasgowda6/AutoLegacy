import React, { useEffect, useState, type FormEvent } from 'react';
import { api, type Expert, type Knowledge, type KnowledgeDraft } from '../api';
import { AudioCapture } from './AudioCapture';

const listFields = [
  ['symptoms', 'Symptoms'], ['operating_conditions', 'Operating conditions'], ['possible_causes', 'Possible causes'],
  ['diagnostic_steps', 'Checks to consider'], ['observed_test_results', 'Test results actually observed'], ['common_mistakes', 'Common mistakes'], ['safety_precautions', 'Safety precautions'],
] as const;

function content(record: Knowledge): KnowledgeDraft {
  const { problem, vehicle_make, vehicle_model, engine_type, symptoms, operating_conditions, possible_causes,
    diagnostic_steps, observed_test_results, confirmed_cause, solution, expert_insight, common_mistakes, safety_precautions } = record;
  return { problem, vehicle_make, vehicle_model, engine_type, symptoms, operating_conditions, possible_causes,
    diagnostic_steps, observed_test_results, confirmed_cause, solution, expert_insight, common_mistakes, safety_precautions };
}

function missingDetailQuestions(draft: KnowledgeDraft): string[] {
  const questions: string[] = [];
  if (!draft.vehicle_make || !draft.vehicle_model) questions.push('Which vehicle make and model was involved?');
  if (!draft.observed_test_results.length) questions.push('Which tests were actually performed, and what did each show?');
  if (!draft.confirmed_cause) questions.push('Was a cause confirmed? If so, which observation established it?');
  if (!draft.solution) questions.push('What repair was completed, and what happened when it was checked afterward?');
  return questions;
}

export function InterviewPage({ experts, selectedExpert, navigate }: { experts: Expert[]; selectedExpert: string; navigate: (target: string) => void }) {
  const [expertId, setExpertId] = useState(selectedExpert || experts[0]?.id || '');
  const [transcript, setTranscript] = useState('');
  const [mode, setMode] = useState<'text' | 'audio'>('text');
  const [draft, setDraft] = useState<KnowledgeDraft | null>(null);
  const [clarificationPrompt, setClarificationPrompt] = useState('');
  const [expertReply, setExpertReply] = useState('');
  const [busy, setBusy] = useState(false);
  const [audioBusy, setAudioBusy] = useState(false);
  const [error, setError] = useState('');
  const [extractNotice, setExtractNotice] = useState('');
  const [saved, setSaved] = useState<Knowledge | null>(null);
  const [pending, setPending] = useState<Knowledge[]>([]);
  const [reviewer, setReviewer] = useState('');
  const [reviewBusy, setReviewBusy] = useState('');
  const [reviewError, setReviewError] = useState('');
  useEffect(() => { if (!expertId && experts.length) setExpertId(experts[0].id); }, [experts, expertId]);
  useEffect(() => { api.pendingKnowledge().then(setPending).catch(error => setReviewError(error instanceof Error ? error.message : 'Could not load pending knowledge.')); }, []);
  function updateTranscript(text: string) { setTranscript(text); setDraft(null); setSaved(null); setError(''); setExtractNotice(''); }
  async function extract(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); setBusy(true); setError(''); setSaved(null); setExtractNotice('');
    try { setDraft(content(await api.extract(expertId, transcript))); setClarificationPrompt(''); setExpertReply(''); setExtractNotice('Extraction complete. Review the fields below, then submit the record for approval.'); requestAnimationFrame(() => document.getElementById('review')?.scrollIntoView({ behavior: 'smooth', block: 'start' })); }
    catch (error) { setError(error instanceof Error ? error.message : 'Could not extract knowledge.'); }
    finally { setBusy(false); }
  }
  function addExpertReply() {
    if (!clarificationPrompt || !expertReply.trim()) return;
    updateTranscript(`${transcript.trim()}\n\nInterviewer: ${clarificationPrompt}\nExpert: ${expertReply.trim()}`);
    setClarificationPrompt(''); setExpertReply('');
  }
  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); if (!draft) return;
    setBusy(true); setError('');
    try { const record = await api.save(expertId, transcript, draft); setSaved(record); setPending(items => [...items, record]); }
    catch (error) { setError(error instanceof Error ? error.message : 'Could not save knowledge.'); }
    finally { setBusy(false); }
  }
  async function review(record: Knowledge, decision: 'approved' | 'rejected') {
    if (!reviewer.trim()) { setReviewError('Enter the local reviewer name before deciding.'); return; }
    setReviewBusy(record.id); setReviewError('');
    try { await api.reviewKnowledge(record.id, decision, reviewer.trim()); setPending(items => items.filter(item => item.id !== record.id)); }
    catch (error) { setReviewError(error instanceof Error ? error.message : 'Could not review knowledge.'); }
    finally { setReviewBusy(''); }
  }
  return <main className="page-content interview-page" id="interview">
    <section className="hero"><p className="eyebrow">Expert Interview</p><h1>Capture the experience<br/>behind the diagnosis.</h1><p>Write an interview or record a conversation, extract the useful knowledge, then review and save it.</p></section>
    <div className="workflow-strip" aria-label="Interview workflow"><span><b>01</b> Capture the interview</span><span><b>02</b> Check extracted facts</span><span><b>03</b> Approve for search</span></div>
    <div className="interview-grid">
      <section className="panel capture-panel"><div className="section-label">Capture knowledge</div>
        <form onSubmit={extract}>
          <label>Expert<select required value={expertId} disabled={busy || audioBusy} onChange={event => { setExpertId(event.target.value); setDraft(null); setSaved(null); }}>{!experts.length && <option value="">Loading experts…</option>}{experts.map(expert => <option key={expert.id} value={expert.id}>{expert.name} — {expert.specialty}</option>)}</select></label>
          <div className="capture-tabs" role="group" aria-label="Interview input method"><button type="button" className={mode === 'text' ? 'active' : ''} disabled={busy || audioBusy} onClick={() => setMode('text')}>Write interview</button><button type="button" className={mode === 'audio' ? 'active' : ''} disabled={busy || audioBusy} onClick={() => setMode('audio')}>Record or upload audio</button></div>
          {mode === 'audio' && <AudioCapture disabled={busy} onBusy={setAudioBusy} onTranscript={text => updateTranscript(transcript ? transcript + '\n\n' + text : text)}/>}
          <label>{mode === 'audio' ? 'Review the transcript' : 'Interview notes or transcript'}<textarea required rows={12} maxLength={20000} value={transcript} disabled={busy || audioBusy} onChange={event => updateTranscript(event.target.value)} placeholder="Describe the vehicle, the symptoms, what you checked, what you confirmed, and the practical lesson. You can paste a full conversation here."/></label>
          <p className="field-hint">{transcript.length.toLocaleString()} / 20,000 characters. Only information in the transcript will be extracted.</p>
          <button className="primary extract-button" disabled={busy || audioBusy || !expertId || !transcript.trim()} aria-busy={busy}>{busy && <span className="extract-spinner" aria-hidden="true"/>}{busy ? 'Extracting knowledge…' : 'Extract knowledge'}</button>
        </form>
        {busy && !draft && <p className="field-hint" role="status">Reading the interview and preparing fields for your review…</p>}
        {extractNotice && <p className="extract-success" role="status">{extractNotice}</p>}
        {error && <p className="form-error" role="alert">{error}</p>}
      </section>
    </div>
    {draft && <section className="panel review-panel" id="review"><div className="section-label">Review extracted knowledge</div><h2>Extraction complete. Check the details.</h2><p className="field-hint">Edit anything that needs correcting, then submit for approval. Empty fields mean the interview did not provide that information.</p>
      {missingDetailQuestions(draft).length > 0 && <div className="interview-clarification">
        <h3>Ask for missing details</h3><p>These are questions to ask the expert, not facts the app can fill in. You may save an incomplete record if the expert does not know.</p>
        <div className="clarification-options">{missingDetailQuestions(draft).map(prompt => <button type="button" className={clarificationPrompt === prompt ? 'secondary selected' : 'secondary'} key={prompt} onClick={() => { setClarificationPrompt(prompt); setExpertReply(''); }}>{prompt}</button>)}</div>
        {clarificationPrompt && <div className="clarification-reply"><label>Expert's reply to: {clarificationPrompt}<textarea rows={3} value={expertReply} onChange={event => setExpertReply(event.target.value)} placeholder="Record only what the expert actually says"/></label><button type="button" className="primary" disabled={!expertReply.trim()} onClick={addExpertReply}>Add reply to transcript</button><p className="field-hint">Then run Extract knowledge again so the new answer is reviewed with the whole interview.</p></div>}
      </div>}
      <form onSubmit={save}><fieldset disabled={busy || !!saved}>
        <label>Problem<input required value={draft.problem} maxLength={20000} onChange={event => setDraft({ ...draft, problem: event.target.value })}/></label>
        <div className="vehicle-fields">{([['vehicle_make', 'Vehicle make'], ['vehicle_model', 'Vehicle model'], ['engine_type', 'Engine type']] as const).map(([key, label]) => <label key={key}>{label}<input value={draft[key] || ''} onChange={event => setDraft({ ...draft, [key]: event.target.value || null })}/></label>)}</div>
        <div className="review-fields">{listFields.map(([key, label]) => <label key={key}>{label}<textarea rows={4} value={draft[key].join('\n')} onChange={event => setDraft({ ...draft, [key]: event.target.value.split('\n') })}/><small>One item per line</small></label>)}
          {([['confirmed_cause', 'Confirmed cause'], ['solution', 'Solution'], ['expert_insight', 'Practical expert insight']] as const).map(([key, label]) => <label key={key}>{label}<textarea rows={4} value={draft[key] || ''} onChange={event => setDraft({ ...draft, [key]: event.target.value || null })}/></label>)}
        </div>
        <button className="primary" disabled={busy || !!saved}>{busy ? 'Saving…' : saved ? 'Submitted for review' : 'Submit for review'}</button>
      </fieldset></form>
      {saved && <div className="saved-state" role="status"><h3>Submitted for review.</h3><p>This interview will become searchable only after approval in the local review queue below.</p><button className="text-button" onClick={() => { updateTranscript(''); setDraft(null); window.scrollTo({ top: 0, behavior: 'smooth' }); }}>Capture another interview</button></div>}
    </section>}
    <section className="panel review-panel" id="review-queue"><div className="section-label">Local review queue</div><h2>Check knowledge before search uses it.</h2><p className="field-hint">This local demo has no user accounts. The reviewer name records who made the decision; it is not authentication.</p>
      <label>Reviewer name<input value={reviewer} onChange={event => setReviewer(event.target.value)} placeholder="Your name"/></label>
      {reviewError && <p className="form-error" role="alert">{reviewError}</p>}
      {!pending.length && <p>No interviews are awaiting review.</p>}
      {pending.map(record => <article key={record.id} className="pending-record"><h3>{record.problem}</h3><p>Submitted for {record.expert_name || 'demo expert'} · {record.vehicle_make || 'Vehicle unspecified'} {record.vehicle_model || ''}</p>
        <p><strong>Observed results:</strong> {record.observed_test_results.join('; ') || 'None recorded'}</p><p><strong>Confirmed cause:</strong> {record.confirmed_cause || 'Not recorded'}</p><p><strong>Solution:</strong> {record.solution || 'Not recorded'}</p>
        {(!record.confirmed_cause || !record.solution) && <p className="review-caution">Cause or solution is missing. Check the original interview before approval; search may find this record, but it cannot supply facts that were not recorded.</p>}
        <details><summary>Review all extracted fields</summary><pre style={{ whiteSpace: 'pre-wrap', overflowWrap: 'anywhere' }}>{JSON.stringify({ problem: record.problem, vehicle_make: record.vehicle_make, vehicle_model: record.vehicle_model, engine_type: record.engine_type, symptoms: record.symptoms, operating_conditions: record.operating_conditions, possible_causes: record.possible_causes, diagnostic_steps: record.diagnostic_steps, observed_test_results: record.observed_test_results, confirmed_cause: record.confirmed_cause, solution: record.solution, expert_insight: record.expert_insight, common_mistakes: record.common_mistakes, safety_precautions: record.safety_precautions }, null, 2)}</pre></details>
        <details><summary>Read original transcript</summary><p style={{ whiteSpace: 'pre-wrap' }}>{record.original_transcript}</p></details>
        <div className="review-actions"><button className="primary" disabled={!!reviewBusy} onClick={() => review(record, 'approved')}>Approve for search</button><button className="secondary" disabled={!!reviewBusy} onClick={() => review(record, 'rejected')}>Reject</button></div>
      </article>)}
    </section>
    <aside className="panel interview-guide"><div className="section-label">Questions to ask</div><h2>Find the practical lesson.</h2><ul><li>Which vehicle and engine were involved?</li><li>What symptoms appeared, and under which conditions?</li><li>Which checks did you consider?</li><li>Which tests were actually performed, and what did each show?</li><li>What was confirmed, and what fixed it?</li><li>What would a younger mechanic miss?</li><li>What mistakes or safety precautions matter?</li></ul><p>All expert profiles are synthetic characters for this demonstration.</p></aside>
  </main>;
}
