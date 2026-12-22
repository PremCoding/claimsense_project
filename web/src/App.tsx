import { useEffect, useMemo, useRef, useState } from "react";
import {
  Activity, AlertTriangle, ArrowUpRight, CheckCircle2, ChevronRight,
  Clock3, FileText, Filter, Search, ShieldCheck, ShieldAlert, Sparkles,
  XCircle, RefreshCw, LoaderCircle
} from "lucide-react";
import "./style.css";

const API = (import.meta.env.VITE_API_URL || "http://localhost:8000").replace(/\/$/, "");
type Claim = { claim_id: string; product: string; claim_type: string; claimed_amount: number; status: string; incident_date?: string };
type EventRow = { type: string; message: string; data?: any };

const money = (n: number) => `₹${Number(n || 0).toLocaleString("en-IN")}`;
const ageLabel = (date?: string) => {
  if (!date) return "Date not supplied";
  const days = Math.max(0, Math.floor((Date.now() - new Date(`${date}T00:00:00`).getTime()) / 86400000));
  return `${days} day${days === 1 ? "" : "s"} ago`;
};

export default function App() {
  const [claims, setClaims] = useState<Claim[]>([]);
  const [selected, setSelected] = useState<Claim | null>(null);
  const [detail, setDetail] = useState<any>(null);
  const [result, setResult] = useState<any>(null);
  const [events, setEvents] = useState<EventRow[]>([]);
  const [busy, setBusy] = useState(false);
  const [loadingClaims, setLoadingClaims] = useState(true);
  const [loadingDetail, setLoadingDetail] = useState(false);
  const [thread, setThread] = useState("");
  const [error, setError] = useState("");
  const [query, setQuery] = useState("");
  const [product, setProduct] = useState("ALL");
  const [reviewer, setReviewer] = useState("Demo Claims Handler");
  const [note, setNote] = useState("");
  const [override, setOverride] = useState("");
  const [approvalBusy, setApprovalBusy] = useState(false);
  const abortRef = useRef<AbortController | null>(null);

  const filtered = useMemo(() => claims.filter(c =>
    (product === "ALL" || c.product === product) &&
    `${c.claim_id} ${c.product} ${c.claim_type}`.toLowerCase().includes(query.toLowerCase())
  ), [claims, product, query]);

  async function loadClaims() {
    setLoadingClaims(true); setError("");
    try {
      const r = await fetch(`${API}/claims`);
      if (!r.ok) throw new Error(`Claims API returned HTTP ${r.status}: ${await r.text()}`);
      const data = await r.json();
      const rows: Claim[] = Array.isArray(data) ? data : Array.isArray(data?.result) ? data.result : [];
      setClaims(rows);
      if (selected) setSelected(rows.find(x => x.claim_id === selected.claim_id) || null);
    } catch (e) { setError(e instanceof Error ? e.message : "Unable to load claims."); }
    finally { setLoadingClaims(false); }
  }

  useEffect(() => { void loadClaims(); return () => abortRef.current?.abort(); }, []);

  async function openClaim(c: Claim) {
    abortRef.current?.abort();
    setSelected(c); setDetail(null); setResult(null); setEvents([]); setThread(""); setError(""); setNote(""); setOverride("");
    setLoadingDetail(true);
    try {
      const r = await fetch(`${API}/claims/${c.claim_id}`);
      if (!r.ok) throw new Error(`Claim details returned HTTP ${r.status}: ${await r.text()}`);
      setDetail(await r.json());
    } catch (e) { setError(e instanceof Error ? e.message : "Unable to load claim details."); }
    finally { setLoadingDetail(false); }
  }

  async function readSSE(response: Response, onEvent: (name: string, data: any) => void) {
    if (!response.body) throw new Error("The API returned no streaming response body.");
    const reader = response.body.getReader(); const decoder = new TextDecoder(); let buffer = "";
    const dispatch = (frame: string) => {
      let name = "message"; const data: string[] = [];
      frame.split(/\r?\n/).forEach(line => {
        if (line.startsWith("event:")) name = line.slice(6).trim();
        else if (line.startsWith("data:")) data.push(line.slice(5).trimStart());
      });
      if (data.length) { const raw = data.join("\n"); try { onEvent(name, JSON.parse(raw)); } catch { onEvent(name, { message: raw }); } }
    };
    try {
      while (true) {
        const { value, done } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        const frames = buffer.split(/\r?\n\r?\n/); buffer = frames.pop() || "";
        frames.forEach(dispatch);
      }
      buffer += decoder.decode(); if (buffer.trim()) dispatch(buffer);
    } finally { reader.releaseLock(); }
  }

  async function runTriage() {
    if (!selected || busy) return;
    abortRef.current?.abort(); const controller = new AbortController(); abortRef.current = controller;
    setBusy(true); setEvents([]); setResult(null); setThread(""); setError("");
    try {
      const r = await fetch(`${API}/claims/${selected.claim_id}/triage`, { method: "POST", headers: { Accept: "text/event-stream" }, signal: controller.signal });
      if (!r.ok) throw new Error(`Triage API returned HTTP ${r.status}: ${await r.text()}`);
      await readSSE(r, (name, data) => {
        const message = data.node ? data.node.replaceAll("_", " ") : data.message || data.decision || data.status || name;
        setEvents(old => [...old, { type: name, message, data }]);
        if (name === "decision") setResult(data);
        if (name === "approval_required") setThread(data.thread_id || "");
        if (name === "error") setError(data.message || "Triage execution failed.");
      });
    } catch (e) {
      if (!(e instanceof DOMException && e.name === "AbortError")) setError(e instanceof Error ? e.message : "Triage failed.");
    } finally { setBusy(false); }
  }

  function stopTriage() { abortRef.current?.abort(); setBusy(false); setEvents(old => [...old, { type: "stopped", message: "Stream stopped by handler" }]); }

  async function submitApproval(action: "approve" | "reject" | "edit") {
    if (!thread) return;
    if (action === "edit" && (!note.trim() || override.trim() === "" || !Number.isFinite(Number(override)))) {
      setError("An edited payout requires a valid amount and an explanatory note."); return;
    }
    setApprovalBusy(true); setError("");
    try {
      const body: any = { action, reviewer, note };
      if (action === "edit") body.payout_override = Number(override);
      const r = await fetch(`${API}/approvals/${thread}`, { method: "POST", headers: { "Content-Type": "application/json", Accept: "application/json" }, body: JSON.stringify(body) });
      const data = await r.json(); if (!r.ok) throw new Error(data.detail || `Approval API returned HTTP ${r.status}`);
      setResult((old: any) => ({ ...(old || {}), approval_result: data }));
      setEvents(old => [...old, { type: "approval", message: action === "approve" ? "Recommendation approved and action recorded" : action === "edit" ? "Edited recommendation approved and action recorded" : "Recommendation rejected; no write performed" }]);
      setThread("");
    } catch (e) { setError(e instanceof Error ? e.message : "Approval failed."); }
    finally { setApprovalBusy(false); }
  }

  const statusIcon = (decision?: string) => decision === "REFER_SIU" ? <ShieldAlert /> : decision === "COVERED" ? <CheckCircle2 /> : decision === "NOT_COVERED" ? <XCircle /> : <FileText />;

  return <div className="app-shell">
    <aside className="sidebar">
      <div className="brand"><div className="brand-mark"><ShieldCheck size={23}/></div><div><strong>ClaimSense</strong><span>ASTER GENERAL INSURANCE</span></div></div>
      <div className="nav-item active"><Activity size={17}/> Claims workspace</div>
      <div className="service-state"><i/> Agent services online</div>
      <div className="sidebar-bottom"><span>AGI · CLAIMS OPERATIONS</span><small>Agentic triage environment</small></div>
    </aside>

    <main className="main-content">
      <header className="page-header"><div><div className="eyebrow">CLAIMS OPERATIONS <span>/</span> WORKSPACE</div><h1>Claims triage</h1><p>Review open claims and inspect explainable agent recommendations.</p></div><div className="handler"><div className="handler-avatar">CH</div><div><b>Claims Handler</b><small>Demo access</small></div></div></header>

      <section className="metric-grid">
        <div className="metric-card"><div className="metric-label">Open claims <span className="metric-icon blue"><FileText size={16}/></span></div><strong>{loadingClaims ? "—" : claims.length}</strong><small>Awaiting triage</small></div>
        <div className="metric-card"><div className="metric-label">AI workflow <span className="metric-icon violet"><Sparkles size={16}/></span></div><strong>LangGraph</strong><small>Stateful orchestration</small></div>
        <div className="metric-card"><div className="metric-label">Decision control <span className="metric-icon green"><ShieldCheck size={16}/></span></div><strong>Human-led</strong><small>Approval for coverage decisions</small></div>
      </section>

      {error && <div className="error-banner"><AlertTriangle size={17}/><span>{error}</span><button onClick={() => setError("")} aria-label="Dismiss error"><XCircle size={16}/></button></div>}

      <div className="workspace-grid">
        <section className="surface queue-panel">
          <div className="panel-heading"><div><div className="section-kicker">WORK QUEUE</div><h2>Open claims</h2><p>Select a claim to review its details.</p></div><button className="icon-button" onClick={loadClaims} title="Refresh claims" disabled={loadingClaims}><RefreshCw size={17}/></button></div>
          <div className="queue-tools"><div className="search-box"><Search size={16}/><input value={query} onChange={e => setQuery(e.target.value)} placeholder="Search claim ID or type"/></div><div className="filter-box"><Filter size={15}/><select value={product} onChange={e => setProduct(e.target.value)}><option value="ALL">All products</option><option value="MOTOR">Motor</option><option value="HOME">Home</option><option value="TRAVEL">Travel</option></select></div></div>
          <div className="queue-count">Showing <b>{filtered.length}</b> of {claims.length} open claims</div>
          <div className="claim-list" role="list">
            {loadingClaims && <div className="list-state"><LoaderCircle className="spin"/> Loading claims…</div>}
            {!loadingClaims && filtered.length === 0 && <div className="list-state"><Search size={22}/><b>No matching claims</b><span>Try another search or product filter.</span></div>}
            {filtered.map(c => <button role="listitem" className={`claim-row ${selected?.claim_id === c.claim_id ? "selected" : ""}`} key={c.claim_id} onClick={() => openClaim(c)}>
              <div className={`product-avatar ${c.product.toLowerCase()}`}>{c.product.slice(0,1)}</div><div className="claim-identity"><b>{c.claim_id}</b><span>{c.product} <i>·</i> {c.claim_type.replaceAll("_", " ")}</span></div><div className="claim-value"><b>{money(c.claimed_amount)}</b><span>{ageLabel(c.incident_date)}</span></div><ChevronRight size={16} className="row-chevron"/>
            </button>)}
          </div>
        </section>

        <section className="surface assessment-panel">
          <div className="panel-heading assessment-heading"><div><div className="section-kicker">AI-ASSISTED REVIEW</div><h2>Agent assessment</h2><p>{selected ? selected.claim_id : "Choose a claim from the queue"}</p></div>
            {selected && <div className="run-actions">{busy ? <button className="button-quiet" onClick={stopTriage}>Stop run</button> : <button className="button-primary" onClick={runTriage}><Sparkles size={15}/> {result ? "Run again" : "Start triage"}</button>}</div>}
          </div>
          {!selected ? <div className="empty-assessment"><div className="empty-icon"><FileText size={25}/></div><h3>No claim selected</h3><p>Select a claim from the queue to inspect evidence and start the LangGraph workflow.</p></div> : <>
            {loadingDetail ? <div className="detail-loading"><LoaderCircle className="spin"/> Loading claim details…</div> : detail && <>
              <div className="claim-overview"><div><span className="overview-label">PRODUCT</span><b>{selected.product}</b></div><div><span className="overview-label">CLAIM TYPE</span><b>{selected.claim_type.replaceAll("_", " ")}</b></div><div><span className="overview-label">CLAIMED AMOUNT</span><b>{money(selected.claimed_amount)}</b></div><div><span className="overview-label">INCIDENT DATE</span><b>{selected.incident_date || detail.incident_date || "Not supplied"}</b></div></div>
              <div className="evidence-card"><div className="card-title"><FileText size={16}/> Claimant statement <span className="safe-tag">PII redacted</span></div><p>{detail.claimant_statement || "No claimant statement supplied."}</p></div>
              <div className="evidence-card compact-evidence"><div className="card-title">Documents received</div><div className="document-tags">{(detail.documents_received || []).length ? detail.documents_received.map((d: string) => <span key={d}><CheckCircle2 size={12}/>{d.replaceAll("_", " ")}</span>) : <span>No documents listed</span>}</div></div>
            </>}

            <div className="execution-section"><div className="execution-title"><div><Activity size={17}/><b>Live agent execution</b></div><span className={busy ? "running-label" : "idle-label"}>{busy ? <><i/> RUNNING</> : events.length ? "RUN COMPLETE" : "READY"}</span></div>
              {!events.length ? <div className="execution-empty"><Clock3 size={17}/> Execution events will appear here when triage starts.</div> : <div className="event-list">{events.map((ev, i) => <div className={`execution-event ${ev.type}`} key={i}><span className="event-marker">{ev.type === "decision" ? <CheckCircle2 size={13}/> : ev.type === "error" ? <AlertTriangle size={13}/> : <span/>}</span><div><b>{ev.type.replaceAll("_", " ")}</b><span>{ev.message}</span></div></div>)}</div>}
            </div>

            {result && <div className={`decision-card ${String(result.decision).toLowerCase()}`}><div className="decision-top"><div className="decision-heading">{statusIcon(result.decision)}<div><span>AGENT RECOMMENDATION</span><h3>{result.decision?.replaceAll("_", " ")}</h3></div></div><span className="clause-pill">{result.primary_clause}</span></div><p className="decision-rationale">{result.rationale}</p>
              <div className="decision-facts">{result.payout_amount > 0 && <div><span>Recommended payout</span><b>{money(result.payout_amount)}</b></div>}{result.missing_documents?.length > 0 && <div><span>Missing documents</span><b>{result.missing_documents.join(", ")}</b></div>}{result.fraud_indicators?.length > 0 && <div><span>Fraud indicators</span><b>{result.fraud_indicators.join(", ")}</b></div>}</div>
              <div className="citations"><b>Policy citations</b>{(result.cited_clauses || []).map((c: string) => <span key={c}>{c}</span>)}</div>
              {result.decision === "REFER_SIU" && <div className="route-notice"><ShieldAlert size={17}/><div><b>SIU referral path</b><span>This claim is routed to the Special Investigations Unit. No payout is issued.</span></div></div>}
              {result.decision === "NEEDS_INFO" && <div className="route-notice info"><FileText size={17}/><div><b>Document request path</b><span>The missing-document request is recorded. No payout is issued.</span></div></div>}
              {result.approval_result && <div className="approval-complete"><CheckCircle2 size={16}/> Approval response received. {result.approval_result.execution_status || result.approval_result.status || "Action processed"}.</div>}
              {thread && (result.decision === "COVERED" || result.decision === "NOT_COVERED") && <div className="approval-card"><div className="approval-title"><ShieldCheck size={18}/><div><b>Handler approval required</b><span>Review the exact action before writing to the claims outbox.</span></div></div><label>Reviewer</label><input className="approval-input" value={reviewer} onChange={e => setReviewer(e.target.value)} /><label>Review note</label><textarea className="approval-input" value={note} onChange={e => setNote(e.target.value)} placeholder="Add a note (required when editing or rejecting)" rows={2}/>
                {result.decision === "COVERED" && <><label>Optional payout override (INR)</label><input className="approval-input" type="number" min="0" value={override} onChange={e => setOverride(e.target.value)} placeholder={`Default: ${result.payout_amount}`}/></>}
                <div className="approval-actions"><button className="button-danger" disabled={approvalBusy} onClick={() => submitApproval("reject")}>Reject</button>{result.decision === "COVERED" && <button className="button-secondary" disabled={approvalBusy} onClick={() => submitApproval("edit")}>Approve edited amount</button>}<button className="button-primary" disabled={approvalBusy || !reviewer.trim()} onClick={() => submitApproval("approve")}>{approvalBusy ? "Submitting…" : "Approve recommendation"}</button></div>
              </div>}
            </div>}
          </>}
        </section>
      </div>
      <footer><ShieldCheck size={15}/> Synthetic-data capstone <i/> No real payments or customer communications <span>ClaimSense · Claims Operations</span></footer>
    </main>
  </div>;
}
