import React, { useEffect, useState, type FormEvent } from 'react';
import { api, type ChatResponse, type Expert } from './api';
import { FeedbackModal } from './components/FeedbackModal';
import { InterviewPage } from './components/InterviewPage';
import { GapPage } from './components/GapPage';
import { ExpertDirectory, ExpertPortrait } from './components/ExpertDirectory';

type Page = 'home' | 'questions' | 'experts' | 'interview' | 'gaps';
function pageFromHash(): Page {
  const hash = location.hash.slice(1);
  if (hash === 'questions' || hash === 'experts' || hash === 'interview' || hash === 'gaps') return hash;
  return 'home';
}

function App() {
  const [question, setQuestion] = useState('');
  const [submitted, setSubmitted] = useState('');
  const [result, setResult] = useState<ChatResponse | null>(null);
  const [clarificationAnswer, setClarificationAnswer] = useState('');
  const [lastClarification, setLastClarification] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [feedback, setFeedback] = useState<'gap' | 'expert' | null>(null);
  const [helpful, setHelpful] = useState<boolean | null>(null);
  const [menuOpen, setMenuOpen] = useState(false);
  const [page, setPage] = useState<Page>(pageFromHash);
  const [experts, setExperts] = useState<Expert[]>([]);
  const [expertsError, setExpertsError] = useState('');
  const [selectedExpert, setSelectedExpert] = useState('');
  function scrollToSection(target: string) {
    if (target === 'home' || target === 'questions' || target === 'experts' || target === 'interview' || target === 'gaps') { window.scrollTo({ top: 0, behavior: 'smooth' }); return; }
    const element = document.getElementById(target);
    const header = document.querySelector('header')?.getBoundingClientRect().height || 76;
    if (element) window.scrollTo({ top: Math.max(0, element.getBoundingClientRect().top + window.scrollY - header - 20), behavior: 'smooth' });
  }
  function navigate(target: string) {
    history.pushState(null, '', `#${target}`);
    setPage(target === 'about' ? 'home' : target as Page); setMenuOpen(false);
    requestAnimationFrame(() => scrollToSection(target));
  }
  function loadExperts() {
    setExpertsError('');
    api.experts().then(setExperts).catch(error => setExpertsError(error instanceof Error ? error.message : 'Could not load experts.'));
  }
  useEffect(() => {
    loadExperts();
    const sync = () => { setPage(pageFromHash()); setMenuOpen(false); requestAnimationFrame(() => scrollToSection(location.hash.slice(1) || 'home')); };
    window.addEventListener('hashchange', sync); window.addEventListener('popstate', sync);
    return () => { window.removeEventListener('hashchange', sync); window.removeEventListener('popstate', sync); };
  }, []);
  useEffect(() => { requestAnimationFrame(() => scrollToSection(location.hash.slice(1) || 'home')); }, [page]);
  function interview(expert: Expert) { setSelectedExpert(expert.id); navigate('interview'); }
  const contributors = result?.sources.map(source => experts.find(expert => expert.id === source.expert_id)).filter((expert): expert is Expert => !!expert) || [];
  const shownExperts = [...new Map(contributors.map(expert => [expert.id, expert])).values()];
  const asksForPrice = /\b(buy|purchase|prices?|costs?|shopping)\b|\bhow much\b/i.test(submitted);
  const followUp = result?.clarification_question && !['null', 'none', 'n/a'].includes(result.clarification_question.trim().toLowerCase()) ? result.clarification_question : null;
  async function ask(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!question.trim() || loading) return;
    const text = question.trim();
    setSubmitted(text); setResult(null); setError(''); setLoading(true); setHelpful(null);
    setClarificationAnswer(''); setLastClarification('');
    try {
      const response = await api.ask(text);
      setResult(response);
      setQuestion('');
    } catch (error) {
      setError(error instanceof Error ? error.message : 'Could not answer the question. Please try again.');
    } finally {
      setLoading(false);
    }
  }
  async function answerClarification(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!followUp || !clarificationAnswer.trim() || loading) return;
    const reply = clarificationAnswer.trim();
    const prompt = followUp;
    setLoading(true); setError('');
    try {
      setResult(await api.ask(submitted, { question: prompt, answer: reply }));
      setLastClarification(reply);
      setClarificationAnswer('');
    } catch (issue) {
      setError(issue instanceof Error ? issue.message : 'Could not use that clarification. Try again.');
    } finally { setLoading(false); }
  }
  function openFeedback(kind: 'gap' | 'expert') { setFeedback(kind); }
  return <div className="app-shell">
    <header className="topbar">
      <a className="brand" href="#home" aria-label="AutoLegacy home" onClick={event => { event.preventDefault(); navigate('home'); }}><span className="brand-mark" aria-hidden="true">A<span>✦</span></span><span className="brand-word">AUTO<span>LEGACY</span><small>KNOWLEDGE IN MOTION</small></span></a>
      <nav className={menuOpen ? 'open' : ''} aria-label="Main navigation">{[['home', 'Explore'], ['questions', 'Ask'], ['experts', 'Experts'], ['interview', 'Interview'], ['gaps', 'Knowledge gaps'], ['about', 'About']].map(([target, label]) => <a key={target} href={`#${target}`} onClick={event => { event.preventDefault(); navigate(target); }}>{label}</a>)}</nav>
      <button className="nav-cta" onClick={() => navigate('questions')}>Ask a question <span aria-hidden="true">↗</span></button>
      <button className="menu-toggle" aria-label="Toggle navigation" aria-expanded={menuOpen} onClick={() => setMenuOpen(!menuOpen)}><span/><span/><span/></button>
    </header>
    {page === 'interview' ? <InterviewPage experts={experts} selectedExpert={selectedExpert} navigate={navigate}/> : page === 'gaps' ? <GapPage navigate={navigate}/> : <main id={page === 'home' ? 'home' : undefined} className={`page-content ${page === 'questions' ? 'ask-page' : page === 'experts' ? 'experts-page' : 'home-page'}`}>
      {page === 'home' && <>
      <section className="hero cinematic-hero" aria-label="AutoLegacy introduction" onPointerMove={event => { if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return; const bounds = event.currentTarget.getBoundingClientRect(); event.currentTarget.style.setProperty('--pointer-x', `${(event.clientX - bounds.left) / bounds.width - .5}`); event.currentTarget.style.setProperty('--pointer-y', `${(event.clientY - bounds.top) / bounds.height - .5}`); }} onPointerLeave={event => { event.currentTarget.style.setProperty('--pointer-x', '0'); event.currentTarget.style.setProperty('--pointer-y', '0'); }}>
        <div className="hero-scene" aria-hidden="true"/>
        <div className="hero-copy"><p className="eyebrow"><span className="signal-dot"/> A NEW ERA FOR WORKSHOP KNOWLEDGE</p>
        <h1><span>EXPERIENCE</span><span>SHOULD NEVER</span><em>DISAPPEAR.</em></h1>
        <p className="hero-intro">The insights behind every diagnosis deserve a future. Capture what experts know. Find it when the next question arrives.</p>
        <div className="hero-actions"><button className="hero-primary" onClick={() => navigate('questions')}>Explore knowledge <span aria-hidden="true">↗</span></button><button className="hero-secondary" onClick={() => navigate('interview')}>Capture an interview <span aria-hidden="true">↗</span></button></div></div>
        <div className="hero-meta"><span>01 / 03 <i/> PRESERVE THE KNOW-HOW</span><span>SCROLL TO EXPLORE <b aria-hidden="true">↓</b></span></div>
      </section>
      <section className="value-strip" aria-label="AutoLegacy capabilities"><div><span>01</span><strong>ASK WITH CONTEXT</strong><small>Search approved workshop cases.</small></div><div><span>02</span><strong>TRACE THE SOURCE</strong><small>See which record supports an answer.</small></div><div><span>03</span><strong>CLOSE THE GAP</strong><small>Turn missing knowledge into a reviewed record.</small></div></section>
      <section className="story-section" id="about"><div className="story-heading"><p className="eyebrow">BUILT FOR WHAT COMES NEXT / 02</p><h2>Knowledge moves.<br/><em>Keep it in motion.</em></h2></div><div className="story-steps"><article><span>01 / ASK</span><h3>Find a starting point.</h3><p>Search approved experience and inspect the record behind an answer.</p></article><article><span>02 / CAPTURE</span><h3>Record the reasoning.</h3><p>Turn an interview or audio transcript into reviewable knowledge.</p></article><article><span>03 / IMPROVE</span><h3>Make gaps visible.</h3><p>Ask for missing details, review new records, and link them to the question.</p></article></div><div className="story-actions"><button className="story-link" onClick={() => navigate('questions')}>Ask the knowledge engine <span aria-hidden="true">↗</span></button><button className="story-link" onClick={() => navigate('experts')}>Meet the experts <span aria-hidden="true">↗</span></button><button className="story-link" onClick={() => navigate('interview')}>Explore the interview workflow <span aria-hidden="true">↗</span></button></div></section>
      </>}
      {page === 'questions' && <>
      <section className="search-section" id="questions"><div className="section-heading"><p className="eyebrow">THE KNOWLEDGE ENGINE / 01</p><h1>Every answer<br/><em>starts somewhere.</em></h1><p>Ask a workshop question. AutoLegacy searches approved cases, shows its sources, and asks for a detail when one matters.</p></div>
        <form className="search-form" onSubmit={ask}>
          <label className="sr-only" htmlFor="question">Ask a car question</label>
          <input id="question" value={question} onChange={e => setQuestion(e.target.value)} disabled={loading} maxLength={20000} placeholder="Ask a car question..."/>
          <button aria-label="Search knowledge" disabled={loading}><span>Search knowledge</span><span aria-hidden="true">↗</span></button>
        </form>
        <p className="search-example">TRY AN EXAMPLE <button onClick={() => setQuestion('What caused the Ford Focus rough idle?')}>What caused the Ford Focus rough idle? ↗</button></p>
      </section>
      {error && <div className="notice" role="alert"><span>{error}</span><button onClick={() => setError('')} aria-label="Dismiss">×</button></div>}
      <div className="content-grid">
        <article className="panel answer-card" aria-busy={loading}>
          <div className="section-label">{submitted ? 'Your question' : 'Search approved knowledge'}</div>
          <h2>{submitted || 'Start with a question from the workshop.'}</h2><div className="divider"/>
          {lastClarification && <p className="clarification-history"><strong>Your clarification:</strong> {lastClarification}</p>}
          {loading ? <div className="answer-loading" role="status" aria-live="polite">
            <span className="answer-spinner" aria-hidden="true"/>
            <div><strong>{followUp ? 'Checking your detail' : 'Preparing your answer'}</strong>
              <p>Searching approved records and waiting for Qwen<span className="loading-dots" aria-hidden="true"><span>.</span><span>.</span><span>.</span></span></p></div>
          </div> : result ? <div aria-live="polite" className={result.insufficient_evidence ? 'answer-empty' : 'answer-result'}>
            <p>{result.insufficient_evidence ? followUp ? 'One more detail may help find the right case.' : asksForPrice ? 'There is no approved price or cost information for this question.' : 'No approved record answers this question yet.' : result.answer}</p>
            {result.insufficient_evidence && !followUp && <p className="answer-guidance">{asksForPrice ? 'Try asking about a recorded symptom or diagnosis, such as “What caused the Ford Focus rough idle?” If you need a price, report it as missing knowledge.' : 'Try including the vehicle make and model, the symptom, and when it happens. For example: “Why does my Ford Focus idle roughly when stopped?”'}</p>}
            {followUp && <form className="clarification-form" onSubmit={answerClarification}>
              <label htmlFor="clarification-answer">{followUp}</label>
              <div><input id="clarification-answer" value={clarificationAnswer} onChange={event => setClarificationAnswer(event.target.value)} maxLength={2000} disabled={loading} placeholder="Add the detail you know"/><button className="primary" disabled={loading || !clarificationAnswer.trim()}>Use this detail</button></div>
              <p>Only share an observation you know. It will be checked against approved cases.</p>
            </form>}
            {result.insufficient_evidence && !followUp && <button className="secondary" onClick={() => openFeedback('gap')}>Report missing knowledge</button>}
          </div>
            : submitted ? <p className="answer-meta" role="status">The search did not finish. You can try again.</p>
            : <div className="search-welcome"><p>Ask what happened in a recorded case, which checks were performed, or what was confirmed. Answers appear here with their sources.</p><span>Example: What caused the Ford Focus rough idle?</span></div>}
          {result && <div className="helpful-row"><span>{helpful === null ? 'Was this helpful?' : helpful ? 'Thanks for your feedback.' : 'Thanks — tell us what was missing.'}</span><div><button className={helpful === true ? 'selected' : ''} onClick={() => setHelpful(true)}>Yes</button><button className={helpful === false ? 'selected' : ''} onClick={() => {setHelpful(false);openFeedback('gap');}}>Not quite</button></div></div>}
        </article>
        <aside className="side-column">
          <section className="panel expert-card"><div className="section-label">{result?.insufficient_evidence ? 'No cited contributor' : 'Contributed by'}</div>{shownExperts.length ? shownExperts.map(expert => <div className="expert-entry" key={expert.id}><ExpertPortrait expert={expert}/><div><h3>{expert.name}</h3><p>{expert.specialty} · {expert.experience_years} years</p></div><span className="verified">{expert.synthetic ? 'Demo expert' : 'Added expert'}</span></div>) : result ? <p className="answer-meta">No contributor is attached to this answer.</p> : <p className="answer-meta">Contributors to a search result appear here.</p>}<a className="directory-link" href="#experts" onClick={event => { event.preventDefault(); navigate('experts'); }}>View all {experts.length || ''} experts</a></section>
          <section className="panel documents-card"><div className="section-label">Sources</div>{result?.sources.length ? <ul>{result.sources.map(source => <li key={source.id}><strong>{[source.vehicle_make, source.vehicle_model].filter(Boolean).join(' ') || 'Vehicle unspecified'}</strong><span>{source.problem}</span><small>Synthetic record · {source.id}</small></li>)}</ul> : <p className="answer-meta">{result ? 'No approved source supports this question.' : 'Cited records appear after a search.'}</p>}<div className="feedback-links"><button onClick={() => openFeedback('gap')}>Report a knowledge gap <span>→</span></button><button onClick={() => openFeedback('expert')}>Ask an expert to update <span>→</span></button></div></section>
        </aside>
      </div>
      </>}
      {page === 'experts' && <>
      <ExpertDirectory experts={experts} onCreated={expert => setExperts(items => [...items, expert])} interview={interview} error={expertsError} retry={loadExperts}/>
      </>}
    </main>}
    <footer className="site-footer"><div className="footer-wordmark">AUTO<span>LEGACY</span></div><p>Preserve experience. Find the evidence. Keep learning.</p><div><button onClick={() => navigate('questions')}>Ask a question ↗</button><button onClick={() => navigate('gaps')}>Knowledge gaps ↗</button><button onClick={() => navigate('interview')}>Capture knowledge ↗</button></div><small>© {new Date().getFullYear()} AutoLegacy. All rights reserved. · Local demo with synthetic knowledge.</small></footer>
    {feedback && <FeedbackModal kind={feedback} question={lastClarification ? `${submitted}\nClarification: ${lastClarification}` : submitted} close={() => setFeedback(null)}/>}
  </div>;
}
export default App;
