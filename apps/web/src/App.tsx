import { useEffect, useMemo, useState } from 'react';
import { useGSAP } from '@gsap/react';
import gsap from 'gsap';
import {
  AlertTriangle, ArrowUpRight, ChevronRight, Clock3, Download, FileText, FileUp,
  LoaderCircle, SlidersHorizontal, Trash2, UsersRound, X,
} from 'lucide-react';

type Job = { title: string; skills: string; min_experience: number; required_education: string };
type Weights = { skill_weight: number; experience_weight: number; education_weight: number };
type WeightInputs = { skill_weight: string; experience_weight: string; education_weight: string };
type Analysis = {
  id?: string;
  candidate: {
    name: string; email: string; skills: string[]; experience: number; education: string;
    fallback_reason?: string;
  };
  job_title: string; total_score: number; recommendation: string;
  breakdown: { skill_score: number; experience_score: number; education_score: number };
  matched_skills: string[]; missing_skills: string[]; reasoning: string; source: string; model: string;
  fallback_reason?: string; score_weights?: Weights; created_at?: string | null;
};
type Batch = {
  id: string; status: string;
  items: { filename: string; status: string; error: string }[];
  results: Analysis[]; total_count: number; completed_count: number; failed_count: number;
};

const presets: Record<string, Job> = {
  'AI & Backend Engineer': { title: 'AI & Backend Engineer', skills: 'Python, FastAPI, LangChain, Docker, Kubernetes', min_experience: 3, required_education: 'B.Tech' },
  'ML / AI Engineer': { title: 'ML / AI Engineer', skills: 'Python, PyTorch, Machine Learning, Deep Learning, Docker', min_experience: 3, required_education: 'M.Tech' },
  'Frontend Developer': { title: 'Frontend Developer', skills: 'JavaScript, TypeScript, React, HTML, CSS', min_experience: 2, required_education: 'B.Tech' },
  'Data Analyst': { title: 'Data Analyst', skills: 'Python, SQL, Pandas, Excel, Power BI', min_experience: 2, required_education: 'B.Tech' },
  Custom: { title: '', skills: '', min_experience: 0, required_education: '' },
};
const emptyJob = presets['AI & Backend Engineer'];
const DEFAULT_WEIGHTS: WeightInputs = { skill_weight: '50', experience_weight: '30', education_weight: '20' };
const WEIGHT_KEYS = ['skill_weight', 'experience_weight', 'education_weight'] as const;

const FALLBACK_MESSAGES: Record<string, string> = {
  llm_not_configured: 'AI-assisted analysis was requested, but the server has no valid Groq API key configured (check GROQ_API_KEY in the server .env), so this assessment used deterministic fallback scoring instead.',
  llm_authentication_failed: 'AI-assisted analysis was requested, but Groq rejected the server API key (authentication failed). Check GROQ_API_KEY in the server .env — this assessment used deterministic fallback scoring instead.',
  llm_rate_limited: 'AI-assisted analysis was requested, but the Groq rate limit was reached, so this assessment used deterministic fallback scoring instead. Please retry shortly.',
  llm_timeout: 'AI-assisted analysis was requested, but the LLM request timed out, so this assessment used deterministic fallback scoring instead.',
  llm_unavailable: 'AI-assisted analysis was requested, but the LLM service was unreachable, so this assessment used deterministic fallback scoring instead.',
  llm_request_failed: 'AI-assisted analysis was requested, but the LLM request failed, so this assessment used deterministic fallback scoring instead.',
};

const api = async <T,>(path: string, init?: RequestInit): Promise<T> => {
  const response = await fetch(`/api${path}`, init);
  if (!response.ok) {
    const data = await response.json().catch(() => ({}));
    throw new Error(data.error?.message || data.detail?.message || data.detail || data.message || `Request failed (${response.status})`);
  }
  if (response.status === 204) return {} as T;
  return response.json();
};

const appendWeights = (body: FormData, weights: Weights) => {
  body.append('skill_weight', String(weights.skill_weight));
  body.append('experience_weight', String(weights.experience_weight));
  body.append('education_weight', String(weights.education_weight));
};

const jobForm = (job: Job, weights: Weights, llm: boolean) => {
  const body = new FormData();
  body.append('title', job.title);
  body.append('skills', job.skills);
  body.append('min_experience', String(job.min_experience));
  body.append('required_education', job.required_education);
  body.append('use_llm', String(llm));
  appendWeights(body, weights);
  return body;
};

const fileForm = (job: Job, file: File | undefined, text: string | undefined, llm: boolean, weights: Weights) => {
  const body = jobForm(job, weights, llm);
  if (file) body.append('file', file);
  if (text) body.append('text', text);
  return body;
};

const saveBlob = (data: Blob, name: string) => {
  const a = document.createElement('a');
  a.href = URL.createObjectURL(data);
  a.download = name;
  a.click();
  URL.revokeObjectURL(a.href);
};

const formatDate = (value?: string | null) => {
  if (!value) return '';
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  // Backend timestamps carry an explicit UTC offset; render them in IST
  // (Asia/Kolkata, UTC+5:30) regardless of the viewer's machine timezone.
  const ist = new Intl.DateTimeFormat('en-IN', {
    dateStyle: 'medium', timeStyle: 'short', timeZone: 'Asia/Kolkata',
  }).format(date);
  return `${ist} IST`;
};

const sameFile = (a: File, b: File) => a.name === b.name && a.size === b.size && a.lastModified === b.lastModified;

export default function App() {
  const [view, setView] = useState<'review' | 'batch' | 'history'>('review');
  const [job, setJob] = useState<Job>(emptyJob);
  const [preset, setPreset] = useState('AI & Backend Engineer');
  const [llm, setLlm] = useState(true);
  const [weights, setWeights] = useState<WeightInputs>(DEFAULT_WEIGHTS);
  const [file, setFile] = useState<File | null>(null);
  const [batchFiles, setBatchFiles] = useState<File[]>([]);
  const [paste, setPaste] = useState('');
  const [record, setRecord] = useState<Analysis | null>(null);
  const [batch, setBatch] = useState<Batch | null>(null);
  const [history, setHistory] = useState<Analysis[]>([]);
  const [selected, setSelected] = useState<Analysis | null>(null);
  const [busy, setBusy] = useState(false);
  const [progress, setProgress] = useState('');
  const [error, setError] = useState('');
  const [drag, setDrag] = useState(false);
  const [batchDrag, setBatchDrag] = useState(false);
  const [confirmClear, setConfirmClear] = useState(false);

  const skills = useMemo(() => job.skills.split(',').map((s) => s.trim()).filter(Boolean), [job.skills]);
  const weightValues = useMemo(() => ({
    skill_weight: Number(weights.skill_weight),
    experience_weight: Number(weights.experience_weight),
    education_weight: Number(weights.education_weight),
  }), [weights]);
  const weightTotal = weightValues.skill_weight + weightValues.experience_weight + weightValues.education_weight;
  const weightsValid = WEIGHT_KEYS.every((k) => Number.isFinite(weightValues[k]) && weightValues[k] >= 0 && weightValues[k] <= 100)
    && Math.abs(weightTotal - 100) < 0.001;

  useGSAP(() => {
    if (!window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
      gsap.fromTo('.view-enter', { y: 10, opacity: 0 }, { y: 0, opacity: 1, duration: 0.42, ease: 'power2.out', clearProps: 'all' });
    }
  }, [view, record, batch, selected]);

  useEffect(() => { if (view === 'history') void loadHistory(); }, [view]);

  async function loadHistory() {
    setError('');
    try {
      const out = await api<{ items: Analysis[] }>('/analyses?page=1&page_size=100&sort=score');
      setHistory(out.items);
      setSelected(out.items[0] || null);
    } catch (e) { setError(String(e)); }
  }

  async function deleteRecord(target: Analysis) {
    if (!target.id) return;
    try {
      await api(`/analyses/${target.id}`, { method: 'DELETE' });
      const remaining = history.filter((r) => r.id !== target.id);
      setHistory(remaining);
      if (selected?.id === target.id) setSelected(remaining[0] || null);
    } catch (e) { setError(String(e)); }
  }

  async function clearHistory() {
    try {
      await api('/analyses', { method: 'DELETE' });
      setHistory([]);
      setSelected(null);
      setConfirmClear(false);
    } catch (e) { setError(String(e)); }
  }

  function normalizeWeights() {
    const raw = WEIGHT_KEYS.map((k) => Math.max(0, Number(weights[k]) || 0));
    const total = raw.reduce((a, b) => a + b, 0);
    if (total <= 0) { setWeights(DEFAULT_WEIGHTS); return; }
    const scaled = raw.map((v) => (v / total) * 100);
    const ints = scaled.map((v) => Math.floor(v));
    let remainder = 100 - ints.reduce((a, b) => a + b, 0);
    const byFraction = scaled.map((v, i) => ({ i, frac: v - Math.floor(v) })).sort((a, b) => b.frac - a.frac);
    for (const { i } of byFraction) {
      if (remainder <= 0) break;
      ints[i] += 1;
      remainder -= 1;
    }
    setWeights({ skill_weight: String(ints[0]), experience_weight: String(ints[1]), education_weight: String(ints[2]) });
  }

  function update<K extends keyof Job>(key: K, value: Job[K]) { setJob((old) => ({ ...old, [key]: value })); }

  function checkRoleAndWeights(): boolean {
    if (!job.title.trim() || !skills.length) {
      setError('Add a role title and at least one required skill in the role settings.');
      return false;
    }
    if (!weightsValid) {
      setError(`Score weights must total 100% (currently ${Number.isFinite(weightTotal) ? weightTotal : 0}%). Use Normalize or Reset in the role brief.`);
      return false;
    }
    return true;
  }

  async function analyze() {
    setError('');
    if (!checkRoleAndWeights()) return;
    if (!file && !paste.trim()) { setError('Choose a resume file or paste resume text to continue.'); return; }
    setBusy(true);
    try {
      const result = await api<Analysis>('/analyze', { method: 'POST', body: fileForm(job, file || undefined, paste || undefined, llm, weightValues) });
      setRecord(result);
    } catch (e) { setError(String(e)); } finally { setBusy(false); }
  }

  async function runBatch() {
    setError('');
    if (!checkRoleAndWeights()) return;
    if (!batchFiles.length) { setError('Choose one or more resume files to rank.'); return; }
    setBusy(true);
    setBatch(null);
    try {
      const body = jobForm(job, weightValues, llm);
      batchFiles.forEach((f) => body.append('files', f));
      const started = await api<{ id: string }>('/batch', { method: 'POST', body });
      let finished: Batch | null = null;
      for (let i = 0; i < 120; i += 1) {
        setProgress(`Reviewing files · ${i + 1}s`);
        const state = await api<Batch>(`/batch/${started.id}`);
        if (['completed', 'partial', 'failed'].includes(state.status)) { finished = state; break; }
        await new Promise((r) => setTimeout(r, 1000));
      }
      if (!finished) throw new Error('Batch is still processing. Open Batch again in a moment to refresh.');
      setBatch(finished);
      setSelected(finished.results[0] || null);
    } catch (e) { setError(String(e)); } finally { setBusy(false); setProgress(''); }
  }

  function exportRecord(r: Analysis) {
    saveBlob(new Blob([JSON.stringify(r, null, 2)], { type: 'application/json' }), `${r.candidate.name || 'candidate'}-review.json`);
  }

  function addBatchFiles(incoming: FileList | File[]) {
    const next = Array.from(incoming);
    setBatchFiles((old) => [...old, ...next.filter((f) => !old.some((o) => sameFile(o, f)))]);
  }

  const deskLabel = view === 'review' ? 'Candidate review' : view === 'batch' ? 'Batch ranking' : 'Review history';

  return (
    <div className="app-shell">
      <header className="masthead">
        <button
          type="button"
          className="brand"
          aria-label="Resume Analyzer — back to Single review"
          onClick={() => { setView('review'); setError(''); }}
        >
          <span className="brand-mark">R</span><span>Resume Analyzer</span>
        </button>
        <span className="desk-label">Hiring desk <i>·</i> {deskLabel}</span>
        <button className="settings-button" onClick={() => document.body.classList.toggle('settings-open')}><SlidersHorizontal size={15} /> Role setup</button>
      </header>

      <div className="layout">
        <aside className="rail">
          <div className="rail-top">
            <span className="eyebrow light">01 / Role brief</span>
            <h2>Set the lens<br />for review.</h2>
            <p>One set of criteria, carried through every candidate comparison.</p>
          </div>
          <label className="field-label">Preset
            <select value={preset} onChange={(e) => { setPreset(e.target.value); setJob(presets[e.target.value]); }}>
              {Object.keys(presets).map((x) => <option key={x}>{x}</option>)}
            </select>
          </label>
          <label className="field-label">Role title
            <input value={job.title} onChange={(e) => update('title', e.target.value)} placeholder="e.g. Product designer" />
          </label>
          <label className="field-label">Required skills <small>comma separated</small>
            <textarea rows={4} value={job.skills} onChange={(e) => update('skills', e.target.value)} placeholder="Research, Figma, prototyping" />
          </label>
          <div className="rail-pair">
            <label className="field-label">Experience
              <input type="number" min="0" step="0.5" value={job.min_experience} onChange={(e) => update('min_experience', Number(e.target.value))} />
            </label>
            <label className="field-label">Education
              <input value={job.required_education} onChange={(e) => update('required_education', e.target.value)} placeholder="Optional" />
            </label>
          </div>
          <div className="rail-rule" />
          <label className="toggle-row">
            <span><b>AI-assisted analysis</b><small>Fallback scoring remains available</small></span>
            <input type="checkbox" checked={llm} onChange={(e) => setLlm(e.target.checked)} />
          </label>
          <div className="weight-note weights-editor">
            <div className="weights-head">
              <span>Score weighting</span>
              <b className={weightsValid ? '' : 'weights-bad'}>Total {Number.isFinite(weightTotal) ? weightTotal : 0}%</b>
            </div>
            {([['skill_weight', 'Skills'], ['experience_weight', 'Experience'], ['education_weight', 'Education']] as const).map(([key, label]) => (
              <label className="weight-row" key={key}>
                <span>{label}</span>
                <input
                  type="number" min="0" max="100" step="1"
                  aria-label={`${label} weight (%)`}
                  value={weights[key]}
                  onChange={(e) => setWeights((old) => ({ ...old, [key]: e.target.value }))}
                />
                <span className="weight-pct">%</span>
              </label>
            ))}
            {!weightsValid && <p className="weights-hint">Weights must be 0–100 and total 100%.</p>}
            <div className="weights-actions">
              <button type="button" onClick={normalizeWeights}>Normalize to 100%</button>
              <button type="button" onClick={() => setWeights(DEFAULT_WEIGHTS)}>Reset 50 / 30 / 20</button>
            </div>
            <small className="weights-note-text">Applied to single and batch reviews.</small>
          </div>
          <div className="rail-foot">Scores support a human review. They do not make hiring decisions.</div>
        </aside>

        <main className="main">
          <div className="page-heading">
            <div>
              <span className="eyebrow">Evidence before instinct</span>
              <h1>{view === 'review' ? 'Candidate review' : view === 'batch' ? 'Compare a shortlist' : 'Review history'}</h1>
            </div>
            <p>Read the fit. Check the evidence.<br />Make the call with context.</p>
          </div>

          <nav className="tabs">
            {([['review', FileText, 'Single review'], ['batch', UsersRound, 'Batch ranking'], ['history', Clock3, 'History']] as const).map(([id, Icon, label]) => (
              <button className={view === id ? 'active' : ''} key={id} onClick={() => { setView(id); setError(''); }}>
                <Icon size={16} />{label}
              </button>
            ))}
          </nav>

          {error && (
            <div role="alert" className="error-box">
              <span>{error}</span>
              <button aria-label="Dismiss error" onClick={() => setError('')}><X size={16} /></button>
            </div>
          )}

          {view === 'review' && (
            <section className="view-enter">
              <div className="context-line">
                <span>Reviewing for</span><strong>{job.title || 'Untitled role'}</strong>
                <p>{skills.slice(0, 5).join(' · ') || 'Add required skills in role setup'}{skills.length > 5 ? ` · +${skills.length - 5} more` : ''}</p>
              </div>
              <div className="intake-head">
                <div><span className="eyebrow">01 / Candidate file</span><h2>Bring a resume into review</h2></div>
                <span className="quiet">PDF, DOCX or TXT · or paste text</span>
              </div>
              <div
                className={`dropzone ${drag ? 'dragging' : ''}`}
                onDragOver={(e) => { e.preventDefault(); setDrag(true); }}
                onDragLeave={() => setDrag(false)}
                onDrop={(e) => { e.preventDefault(); setDrag(false); setFile(e.dataTransfer.files[0] || null); }}
              >
                <input id="resumeFile" type="file" accept=".pdf,.docx,.txt" onChange={(e) => setFile(e.target.files?.[0] || null)} />
                <label htmlFor="resumeFile">
                  <span className="upload-icon"><FileUp size={21} /></span>
                  <b>{file ? file.name : 'Drop a resume here'}</b>
                  <small>{file ? `${(file.size / 1024).toFixed(0)} KB · ready for review` : 'or choose a file from your computer'}</small>
                </label>
              </div>
              <div className="or-line"><span>or work from text</span></div>
              <label className="paste-label">Resume text
                <textarea value={paste} onChange={(e) => setPaste(e.target.value)} rows={7} placeholder="Paste the resume content here. Include experience, skills and education for a more complete review." />
              </label>
              <div className="action-row">
                <span className="quiet">Your file is sent to the configured analysis service.</span>
                <button className="primary" disabled={busy || !weightsValid} onClick={() => void analyze()}>
                  {busy ? <><LoaderCircle className="spin" size={16} />Reading resume</> : <>Analyze candidate <ArrowUpRight size={16} /></>}
                </button>
              </div>
              {record && <Result record={record} onExport={() => exportRecord(record)} />}
            </section>
          )}

          {view === 'batch' && (
            <section className="view-enter">
              <div className="context-line">
                <span>Reviewing for</span><strong>{job.title || 'Untitled role'}</strong>
                <p>{skills.slice(0, 5).join(' · ')}</p>
              </div>
              <div className="intake-head">
                <div><span className="eyebrow">02 / Batch review</span><h2>Compare candidates together</h2></div>
                <span className="quiet">Results are ranked by fit score</span>
              </div>
              <div
                className={`dropzone ${batchDrag ? 'dragging' : ''}`}
                onDragOver={(e) => { e.preventDefault(); setBatchDrag(true); }}
                onDragLeave={() => setBatchDrag(false)}
                onDrop={(e) => { e.preventDefault(); setBatchDrag(false); addBatchFiles(e.dataTransfer.files); }}
              >
                <input
                  id="batchFiles" type="file" multiple accept=".pdf,.docx,.txt"
                  onChange={(e) => { if (e.target.files) addBatchFiles(e.target.files); e.target.value = ''; }}
                />
                <label htmlFor="batchFiles">
                  <span className="upload-icon"><FileUp size={21} /></span>
                  <b>{batchFiles.length ? `${batchFiles.length} file${batchFiles.length === 1 ? '' : 's'} selected` : 'Drop resumes here'}</b>
                  <small>{batchFiles.length ? 'or choose more files from your computer' : 'or choose PDF, DOCX or TXT files from your computer'}</small>
                </label>
              </div>
              {batchFiles.length > 0 && (
                <div className="batch-file-list" aria-label="Selected batch files">
                  {batchFiles.map((f) => (
                    <div className="batch-file" key={`${f.name}-${f.size}-${f.lastModified}`}>
                      <FileText size={14} />
                      <b>{f.name}</b>
                      <span>{(f.size / 1024).toFixed(0)} KB</span>
                      <button
                        type="button"
                        aria-label={`Remove ${f.name}`}
                        title={`Remove ${f.name}`}
                        onClick={() => setBatchFiles((old) => old.filter((o) => !sameFile(o, f)))}
                      >
                        <X size={14} />
                      </button>
                    </div>
                  ))}
                </div>
              )}
              <div className="action-row">
                <span className="quiet">{batchFiles.length ? `${batchFiles.length} file${batchFiles.length === 1 ? '' : 's'} ready to rank` : 'Select at least one resume to rank.'}</span>
                <button className="primary" disabled={busy || !batchFiles.length || !weightsValid} onClick={() => void runBatch()}>
                  {busy ? <><LoaderCircle className="spin" size={16} />{progress || 'Submitting'}</> : 'Analyze batch'}
                </button>
              </div>
              {batch && (
                <>
                  <div className="batch-summary">
                    <b>{batch.completed_count} reviewed</b><span>{batch.failed_count} failed</span>
                    <button
                      className="text-button"
                      aria-label="Export ranking as CSV"
                      title="Export ranking as CSV"
                      onClick={() => saveBlob(new Blob([['Rank,Candidate,Email,Score,Recommendation', '', ...batch.results.map((r, i) => `${i + 1},"${r.candidate.name}","${r.candidate.email}",${r.total_score},"${r.recommendation}"`)].join('\n')], { type: 'text/csv' }), 'candidate-ranking.csv')}
                    >
                      <Download size={15} /> Export ranking
                    </button>
                  </div>
                  <div className="candidate-layout">
                    <CandidateList records={batch.results} selected={selected} onSelect={setSelected} />
                    {selected && <Result record={selected} onExport={() => exportRecord(selected)} />}
                  </div>
                  {batch.items.filter((i) => i.status === 'failed').length > 0 && (
                    <div className="failure-list">
                      <b>Files needing attention</b>
                      {batch.items.filter((i) => i.status === 'failed').map((i) => <p key={i.filename}>{i.filename} — {i.error}</p>)}
                    </div>
                  )}
                </>
              )}
            </section>
          )}

          {view === 'history' && (
            <section className="view-enter">
              <div className="intake-head">
                <div><span className="eyebrow">03 / Archive</span><h2>Past candidate reviews</h2></div>
                <div className="history-actions">
                  <button className="text-button" aria-label="Refresh history" title="Refresh history" onClick={() => void loadHistory()}><Clock3 size={15} /> Refresh history</button>
                  {history.length > 0 && (
                    <>
                      <button
                        className="text-button"
                        aria-label="Export archive as JSON"
                        title="Export archive as JSON"
                        onClick={() => saveBlob(new Blob([JSON.stringify(history, null, 2)], { type: 'application/json' }), 'analysis-history.json')}
                      >
                        <Download size={15} /> Export archive
                      </button>
                      {confirmClear ? (
                        <span className="confirm-inline">
                          Remove all {history.length} review{history.length === 1 ? '' : 's'}?
                          <button type="button" aria-label="Confirm clear history" onClick={() => void clearHistory()}>Yes, clear</button>
                          <button type="button" aria-label="Cancel clear history" onClick={() => setConfirmClear(false)}>Cancel</button>
                        </span>
                      ) : (
                        <button className="text-button danger" aria-label="Clear history" title="Clear history" onClick={() => setConfirmClear(true)}>
                          <Trash2 size={15} /> Clear history
                        </button>
                      )}
                    </>
                  )}
                </div>
              </div>
              {history.length ? (
                <div className="candidate-layout">
                  <CandidateList records={history} selected={selected} onSelect={setSelected} deletable onDelete={(r) => void deleteRecord(r)} />
                  {selected && <Result record={selected} onExport={() => exportRecord(selected)} />}
                </div>
              ) : (
                <div className="empty-state">
                  <FileText size={24} /><h3>No saved reviews yet</h3>
                  <p>Completed candidate reviews will be collected here.</p>
                  <button className="text-button" onClick={() => setView('review')}>Start a review <ChevronRight size={15} /></button>
                </div>
              )}
            </section>
          )}

          <footer className="footer">
            <span>Resume Analyzer</span>
            <span>Human review required <i>·</i> Evidence stays visible</span>
          </footer>
        </main>
      </div>
    </div>
  );
}

function CandidateList({ records, selected, onSelect, deletable = false, onDelete }: {
  records: Analysis[]; selected: Analysis | null; onSelect: (r: Analysis) => void;
  deletable?: boolean; onDelete?: (r: Analysis) => void;
}) {
  const [query, setQuery] = useState('');
  const [order, setOrder] = useState('score');
  const [confirmId, setConfirmId] = useState<string | null>(null);
  const visible = records
    .filter((r) => `${r.candidate.name} ${r.candidate.email} ${r.job_title}`.toLowerCase().includes(query.toLowerCase()))
    .slice()
    .sort((a, b) => (order === 'name' ? a.candidate.name.localeCompare(b.candidate.name) : b.total_score - a.total_score));
  return (
    <div className="candidate-list">
      <div className="list-controls">
        <input value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Find a candidate" aria-label="Find a candidate" />
        <select value={order} onChange={(e) => setOrder(e.target.value)} aria-label="Sort candidates">
          <option value="score">Highest fit</option>
          <option value="name">Name A–Z</option>
        </select>
      </div>
      <div className="list-head">
        <span>{visible.length === 1 ? 'Candidate' : 'Candidates'} · {visible.length}</span>
        <span>Fit</span>
      </div>
      {visible.length ? visible.map((r, i) => {
        const key = r.id || `${r.candidate.email}-${i}`;
        const date = formatDate(r.created_at);
        return (
          <div className={`candidate-row-wrap ${deletable && confirmId === key ? 'confirming' : ''}`} key={key}>
            <div className={`candidate-row ${selected === r ? 'chosen' : ''}`}>
              <button type="button" className="row-main" onClick={() => onSelect(r)} aria-label={`View review for ${r.candidate.name || 'candidate'}`}>
                <span>
                  <i>{String(i + 1).padStart(2, '0')}</i>
                  <b>{r.candidate.name || 'Candidate review'}</b>
                  <small>{r.candidate.email || 'No email provided'}</small>
                  <small className="row-meta">{r.job_title}{date ? ` · ${date}` : ''}</small>
                </span>
              </button>
              <span className="row-side">
                <strong className="row-score">{Math.round(r.total_score)}<small>/100</small></strong>
                {deletable && (
                  <button
                    type="button"
                    className="row-delete"
                    aria-label={`Delete review for ${r.candidate.name || 'candidate'}`}
                    title="Delete this review"
                    onClick={() => setConfirmId(key)}
                  >
                    <Trash2 size={13} />
                  </button>
                )}
              </span>
            </div>
            {deletable && confirmId === key && (
              <div className="delete-confirm" role="alert">
                <span>Remove this review?</span>
                <button
                  type="button"
                  aria-label={`Confirm delete review for ${r.candidate.name || 'candidate'}`}
                  onClick={() => { setConfirmId(null); onDelete?.(r); }}
                >
                  Delete
                </button>
                <button type="button" aria-label="Cancel delete" onClick={() => setConfirmId(null)}>Cancel</button>
              </div>
            )}
          </div>
        );
      }) : <p className="list-empty">No candidates match this search.</p>}
    </div>
  );
}

function Result({ record: r, onExport }: { record: Analysis; onExport: () => void }) {
  const score = Math.max(0, Math.min(100, Math.round(r.total_score || 0)));
  const weights = r.score_weights || { skill_weight: 50, experience_weight: 30, education_weight: 20 };
  const breakdown = [
    ['Skills', r.breakdown?.skill_score || 0, weights.skill_weight],
    ['Experience', r.breakdown?.experience_score || 0, weights.experience_weight],
    ['Education', r.breakdown?.education_score || 0, weights.education_weight],
  ] as const;
  const fallbackReason = r.fallback_reason || r.candidate.fallback_reason || '';
  const showFallback = Boolean(fallbackReason) && (r.source === 'fallback' || r.candidate.fallback_reason);
  const [bannerDismissedFor, setBannerDismissedFor] = useState('');
  const bannerKey = `${r.id || r.candidate.email}-${r.job_title}-${r.total_score}`;
  const bannerVisible = showFallback && bannerDismissedFor !== bannerKey;
  const date = formatDate(r.created_at);

  const exportText = () => {
    const lines = [
      `Candidate review: ${r.candidate.name || 'Candidate review'}`,
      `Role: ${r.job_title}`,
      `Fit score: ${score}/100`,
      `Recommendation: ${r.recommendation || 'Review evidence'}`,
      `Email: ${r.candidate.email || 'Not provided'}`,
      `Experience: ${r.candidate.experience ?? 0} years`,
      `Education: ${r.candidate.education || 'Not specified'}`,
      '',
      'Score breakdown',
      ...breakdown.map(([label, value, max]) => `${label}: ${value}/${max}`),
      '',
      'Matched skills',
      ...(r.matched_skills || []).map((s) => `- ${s}`),
      '',
      'Skills to review',
      ...(r.missing_skills || []).map((s) => `- ${s}`),
      '',
      'Analysis notes',
      r.reasoning || 'No analysis notes.',
      '',
    ];
    saveBlob(new Blob([lines.join('\n')], { type: 'text/plain' }), `${r.candidate.name || 'candidate'}-review.txt`);
  };

  return (
    <article className="result-panel">
      <div className="result-top">
        <span className="eyebrow light">Candidate assessment <i>/</i> role fit</span>
        <div className="result-actions">
          <button className="icon-button" title="Export candidate report" aria-label="Export candidate report (text)" onClick={exportText}><FileText size={15} /></button>
          <button className="icon-button" title="Export candidate JSON" aria-label="Export candidate JSON" onClick={onExport}><Download size={16} /></button>
        </div>
      </div>
      <div className="result-identity">
        <div className="score-number"><b>{score}</b><span>FIT / 100</span></div>
        <div>
          <h2>{r.candidate.name || 'Candidate review'}</h2>
          <div className="result-meta">
            <span className="result-email">{r.candidate.email || 'No email provided'}</span>
            <span className="result-role">{r.job_title || 'Role not specified'}</span>
            {date && <time className="result-date" dateTime={r.created_at || undefined}>{date}</time>}
          </div>
        </div>
        <div className="recommendation">
          <small>Recommendation</small>
          <b>{r.recommendation || 'Review evidence'}</b>
        </div>
      </div>
      <div className="score-track"><span style={{ width: `${score}%` }} /></div>
      {bannerVisible && (
        <div className="fallback-banner" role="alert">
          <AlertTriangle size={16} />
          <span>
            <b>AI analysis fell back to deterministic scoring.</b>{' '}
            {FALLBACK_MESSAGES[fallbackReason] || FALLBACK_MESSAGES.llm_request_failed}
          </span>
          <button type="button" aria-label="Dismiss fallback warning" title="Dismiss" onClick={() => setBannerDismissedFor(bannerKey)}>
            <X size={15} />
          </button>
        </div>
      )}
      <div className="human-note">
        <b>Review the evidence.</b> This score is decision support. Verify the resume before making a hiring decision.
      </div>
      <div className="result-details">
        <section>
          <span className="eyebrow">Candidate details</span>
          <div className="detail-grid">
            <div><small>Experience</small><b>{r.candidate.experience ?? 0} years</b></div>
            <div><small>Education</small><b>{r.candidate.education || 'Not specified'}</b></div>
            <div><small>Analysis</small><b>{r.source === 'llm' ? 'AI-assisted' : 'Deterministic'}</b></div>
          </div>
        </section>
        <section>
          <span className="eyebrow">Score breakdown</span>
          {breakdown.map(([label, value, max]) => (
            <div className="breakdown-row" key={label}>
              <div><span>{label}</span><b>{Number(value).toFixed(0)} <small>/ {max}</small></b></div>
              <div className="mini-track">
                <span style={{ width: `${max ? Math.min(100, Math.max(0, (value / max) * 100)) : 0}%` }} />
              </div>
            </div>
          ))}
        </section>
        <div className="skill-columns">
          <section>
            <span className="eyebrow">Matched <i>· {r.matched_skills?.length || 0}</i></span>
            <div className="skill-list good">
              {r.matched_skills?.length ? r.matched_skills.map((s) => <span key={s}>{s}</span>) : <p>No matched skills identified.</p>}
            </div>
          </section>
          <section>
            <span className="eyebrow">To review <i>· {r.missing_skills?.length || 0}</i></span>
            <div className="skill-list needs">
              {r.missing_skills?.length ? r.missing_skills.map((s) => <span key={s}>{s}</span>) : <p>No missing skills identified.</p>}
            </div>
          </section>
        </div>
        {r.reasoning && <details><summary>Analysis notes</summary><p>{r.reasoning}</p></details>}
      </div>
    </article>
  );
}
