import React, { useEffect, useRef, useState } from 'react';
import { api, type GapAction, type GapRecord, type KnowledgeOption } from '../api';

const labels: Record<GapRecord['status'], string> = {
  open: 'Open', awaiting_clarification: 'Awaiting clarification',
  awaiting_review: 'Needs an approved record', resolved: 'Resolved',
};

function GapCard({ gap, update, navigate }: { gap: GapRecord; update: (gap: GapRecord) => void; navigate: (target: string) => void }) {
  const [text, setText] = useState('');
  const [linked, setLinked] = useState('');
  const [query, setQuery] = useState('');
  const [results, setResults] = useState<KnowledgeOption[]>([]);
  const [selected, setSelected] = useState<KnowledgeOption | null>(null);
  const [linkedTitle, setLinkedTitle] = useState('');
  const [searchBusy, setSearchBusy] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  useEffect(() => {
    if (!gap.linked_knowledge_id) return;
    api.knowledgeOption(gap.linked_knowledge_id).then(item => setLinkedTitle(item.problem)).catch(() => setLinkedTitle(gap.linked_knowledge_id || ''));
  }, [gap.linked_knowledge_id]);
  useEffect(() => {
    if (selected || query.trim().length < 2) { setResults([]); setSearchBusy(false); return; }
    setResults([]); setSearchBusy(true);
    let active = true;
    const timer = window.setTimeout(() => {
      api.searchKnowledge(query.trim()).then(items => { if (active) setResults(items); })
        .catch(issue => { if (active) setError(issue instanceof Error ? issue.message : 'Could not search approved records.'); })
        .finally(() => { if (active) setSearchBusy(false); });
    }, 250);
    return () => { active = false; window.clearTimeout(timer); };
  }, [query, selected]);
  async function act(action: GapAction['action']) {
    setBusy(true); setError('');
    try {
      const result = await api.gapAction(gap.id, { action, text: text.trim(), linked_knowledge_id: linked || undefined });
      update(result); setText('');
    } catch (issue) { setError(issue instanceof Error ? issue.message : 'Could not update the report.'); }
    finally { setBusy(false); }
  }
  return <article className="panel gap-card"><div className={`gap-status gap-status-${gap.status}`}>{labels[gap.status]}</div><h2>{gap.topic}</h2>
    {gap.status === 'awaiting_review' && <p className="gap-next-step"><strong>What happens next:</strong> The expert note has been saved, but it does not finish this report. Capture a case with observed tests and a supported conclusion, submit it for review, then return here to select the approved record and press “Link and resolve.” This status has no automatic timer.</p>}
    {gap.status === 'open' && <p className="gap-next-step"><strong>Next step:</strong> Ask for a missing detail or capture knowledge that answers this report. Resolve it only after selecting a relevant approved record below.</p>}
    {gap.status === 'awaiting_clarification' && <p className="gap-next-step"><strong>Next step:</strong> The reporter should answer the expert’s latest question below. This demo does not send notifications.</p>}
    {gap.question && <p><strong>Original question:</strong> {gap.question}</p>}<p>{gap.details}</p>
    {gap.messages.map((message, index) => <p className="gap-message" key={`${message.created_at}-${index}`}><strong>{message.role === 'expert' ? 'Expert' : 'Reporter'}:</strong> {message.text}</p>)}
    {gap.linked_knowledge_id && <p><strong>Linked knowledge:</strong> {linkedTitle || gap.linked_knowledge_id}</p>}
    {gap.status !== 'resolved' && <div className="gap-actions">
      <label>{gap.status === 'awaiting_clarification' ? 'Your clarification' : 'Expert question or note'}<textarea rows={3} value={text} onChange={event => setText(event.target.value)} placeholder={gap.status === 'awaiting_clarification' ? 'Answer the expert’s question' : 'Ask for a missing detail or record what needs review'}/></label>
      {gap.status === 'awaiting_clarification' ? <button className="primary" disabled={busy || !text.trim()} onClick={() => act('reply')}>Send clarification</button> : <div className="review-actions">
        <button className="secondary" disabled={busy || !text.trim()} onClick={() => act('ask_clarification')}>Ask for clarification</button>
        {gap.status === 'open' && <button className="secondary" disabled={busy || !text.trim()} onClick={() => act('add_expert_note')}>Add expert note</button>}
      </div>}
      {gap.status !== 'awaiting_clarification' && <div className="gap-resolution">
        <label>Approved knowledge record
          <input value={query} onChange={event => { setQuery(event.target.value); setSelected(null); setLinked(''); }} placeholder="Search vehicle or problem" aria-label="Search approved knowledge records" autoComplete="off" />
        </label>
        {selected && <p className="field-hint">Selected: {[selected.vehicle_make, selected.vehicle_model, selected.problem].filter(Boolean).join(' · ')}</p>}
        {!selected && query.trim().length >= 2 && <div className="knowledge-search-results" role="group" aria-label="Matching approved records">
          {searchBusy && <p>Searching…</p>}
          {!searchBusy && !results.length && <p>No matching approved records.</p>}
          {!searchBusy && results.map(item => <button type="button" className="secondary" key={item.id} onClick={() => { setSelected(item); setLinked(item.id); setQuery([item.vehicle_make, item.vehicle_model, item.problem].filter(Boolean).join(' · ')); }}>
            {[item.vehicle_make, item.vehicle_model, item.problem].filter(Boolean).join(' · ')}
          </button>)}
        </div>}
        <button className="primary" disabled={busy || !linked} onClick={() => act('resolve')}>Link and resolve</button>
        <div className="knowledge-other"><strong>Other / no matching record?</strong> Capture a new interview, have it reviewed, then return to link its approved record. <button type="button" className="text-button" onClick={() => navigate('interview')}>Capture knowledge</button></div>
      </div>}
      {error && <p className="form-error" role="alert">{error}</p>}
    </div>}
  </article>;
}

export function GapPage({ navigate }: { navigate: (target: string) => void }) {
  const [gaps, setGaps] = useState<GapRecord[]>([]);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);
  const [resolutionNotice, setResolutionNotice] = useState('');
  const noticeTimer = useRef<number | null>(null);
  useEffect(() => {
    api.gaps().then(setGaps)
      .catch(issue => setError(issue instanceof Error ? issue.message : 'Could not load reports.'))
      .finally(() => setLoading(false));
    return () => { if (noticeTimer.current !== null) window.clearTimeout(noticeTimer.current); };
  }, []);
  function updateGap(updated: GapRecord) {
    setGaps(items => items.map(item => item.id === updated.id ? updated : item));
    if (updated.status === 'resolved') {
      setResolutionNotice(`Resolved: ${updated.topic}. The report is linked to approved knowledge.`);
      if (noticeTimer.current !== null) window.clearTimeout(noticeTimer.current);
      noticeTimer.current = window.setTimeout(() => { setResolutionNotice(''); noticeTimer.current = null; }, 5000);
    }
  }
  const activeGaps = gaps.filter(gap => gap.status !== 'resolved');
  return <main className="page-content gap-page" id="gaps"><section className="hero"><p className="eyebrow">Knowledge gaps</p><h1>Follow each report<br/>through to an answer.</h1><p>Experts can ask for clarification. A report is resolved only after it links to approved knowledge.</p></section>
    <div className="workflow-strip" aria-label="Gap workflow"><span><b>01</b> Report a missing detail</span><span><b>02</b> Clarify with an expert</span><span><b>03</b> Link approved knowledge</span></div>
    <p className="field-hint">This is a local demo without accounts or notifications. The reporter must return to this page to see and answer an expert’s question.</p>
    {error && <p className="form-error" role="alert">{error}</p>}
    {resolutionNotice && <p className="resolution-notice" role="status">{resolutionNotice}</p>}
    <button className="secondary" onClick={() => navigate('interview')}>Capture or review knowledge</button>
    {loading && <p role="status">Loading reports…</p>}
    {!loading && !gaps.length && !error && <p>No reports yet. Submit one from the search page.</p>}
    {!loading && !!gaps.length && !activeGaps.length && !resolutionNotice && <p className="field-hint">No open reports. Resolved reports are kept in the project history.</p>}
    <div className="gap-list">{activeGaps.map(gap => <GapCard key={gap.id} gap={gap} navigate={navigate} update={updateGap}/>)}</div>
  </main>;
}
