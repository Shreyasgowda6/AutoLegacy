import React, { useState, type ChangeEvent, type FormEvent } from 'react';
import { api, type Expert, type ExpertCreate } from '../api';

const emptyExpert: ExpertCreate = { name: '', specialty: '', experience_years: 0, bio: '', photo: null };

export function ExpertPortrait({ expert }: { expert: Expert }) {
  const initials = expert.name.split(/\s+/).filter(Boolean).slice(0, 2).map(part => part[0]).join('').toUpperCase();
  return <div className="expert-portrait">{expert.photo ? <img src={expert.photo} alt={`${expert.name} profile`} /> : <span aria-hidden="true">{initials}</span>}</div>;
}

export function ExpertDirectory({ experts, onCreated, interview, error, retry }: {
  experts: Expert[]; onCreated: (expert: Expert) => void; interview: (expert: Expert) => void;
  error: string; retry: () => void;
}) {
  const [form, setForm] = useState<ExpertCreate>(emptyExpert);
  const [photoError, setPhotoError] = useState('');
  const [saveError, setSaveError] = useState('');
  const [notice, setNotice] = useState('');
  const [saving, setSaving] = useState(false);

  async function choosePhoto(event: ChangeEvent<HTMLInputElement>) {
    setPhotoError('');
    const file = event.target.files?.[0];
    if (!file) { setForm(current => ({ ...current, photo: null })); return; }
    if (!['image/jpeg', 'image/png', 'image/webp'].includes(file.type) || file.size > 512_000) {
      setPhotoError('Choose a JPEG, PNG, or WebP photo under 500 KB.');
      setForm(current => ({ ...current, photo: null }));
      event.target.value = '';
      return;
    }
    const reader = new FileReader();
    reader.onload = () => setForm(current => ({ ...current, photo: typeof reader.result === 'string' ? reader.result : null }));
    reader.onerror = () => setPhotoError('Could not read the selected photo.');
    reader.readAsDataURL(file);
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const fileInput = event.currentTarget.querySelector<HTMLInputElement>('input[type="file"]');
    setSaving(true); setSaveError(''); setNotice('');
    try {
      const created = await api.createExpert({ ...form, name: form.name.trim(), specialty: form.specialty.trim(), bio: form.bio.trim() });
      onCreated(created);
      setForm(emptyExpert);
      if (fileInput) fileInput.value = '';
      setNotice(`${created.name} was added to the expert directory.`);
    } catch (issue) {
      setSaveError(issue instanceof Error ? issue.message : 'Could not add the expert.');
    } finally { setSaving(false); }
  }

  return <section id="experts" className="expert-directory">
    <div className="section-label">Our expert network</div><h1>Meet the people behind the know-how.</h1>
    <p className="directory-intro">Add an expert profile, then capture their practical knowledge in an interview.</p>
    <form className="panel expert-create" onSubmit={submit}>
      <div className="section-label">Add an expert</div>
      <div className="expert-create-fields">
        <label>Full name<input required minLength={2} maxLength={100} value={form.name} onChange={event => setForm({ ...form, name: event.target.value })} placeholder="e.g. Alex Morgan" /></label>
        <label>Specialty<input required minLength={2} maxLength={100} value={form.specialty} onChange={event => setForm({ ...form, specialty: event.target.value })} placeholder="e.g. Vehicle electrical" /></label>
        <label>Years of experience<input required type="number" min={0} max={80} value={form.experience_years} onChange={event => setForm({ ...form, experience_years: Number(event.target.value) })} /></label>
        <label>Profile photo (optional)<input type="file" accept="image/jpeg,image/png,image/webp" onChange={choosePhoto} /> <small>Displayed in a round crop · JPEG, PNG, or WebP · under 500 KB</small></label>
      </div>
      <label>Short bio<textarea required minLength={10} maxLength={1000} rows={3} value={form.bio} onChange={event => setForm({ ...form, bio: event.target.value })} placeholder="Describe this expert’s practical experience." /></label>
      {photoError && <p className="form-error" role="alert">{photoError}</p>}
      {saveError && <p className="form-error" role="alert">{saveError}</p>}
      {notice && <p className="extract-success" role="status">{notice}</p>}
      <button className="primary" disabled={saving || !!photoError}>{saving ? 'Adding expert…' : 'Add expert'}</button>
    </form>
    <div className="section-label expert-list-label">All experts · {experts.length}</div>
    {error && <p className="form-error" role="alert">{error} <button className="text-button" onClick={retry}>Retry</button></p>}
    {!experts.length && !error && <p role="status">Loading experts…</p>}
    <div className="expert-grid">{experts.map(expert => <article className="panel directory-card" key={expert.id}>
      <div className="expert-card-heading"><ExpertPortrait expert={expert}/><span className="synthetic-label">{expert.synthetic ? 'Synthetic profile' : 'Added expert'}</span></div>
      <h3>{expert.name}</h3><p className="expert-specialty">{expert.specialty} · {expert.experience_years} years</p><p>{expert.bio}</p>
      <button className="secondary" onClick={() => interview(expert)}>Interview this expert</button>
    </article>)}</div>
  </section>;
}
