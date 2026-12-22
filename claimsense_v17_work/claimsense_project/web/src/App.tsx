import { useEffect, useMemo, useRef, useState } from "react";
import {
  Activity, AlertTriangle, ArrowUpRight, CheckCircle2, ChevronRight,
  Clock3, FileText, Filter, Search, ShieldCheck, ShieldAlert, Sparkles,
  XCircle, RefreshCw, LoaderCircle, ClipboardCheck, BarChart3
} from "lucide-react";
import "./style.css";

const API = (import.meta.env.VITE_API_URL || "http://localhost:8000").replace(/\/$/, "");
type Claim = {
  claim_id: string; product: string; claim_type: string; claimed_amount: number;
  status: string; incident_date?: string;
  lifecycle?: { decision?: string; payout_amount?: number; primary_clause?: string;
    reviewer?: string; note?: string; recorded_at?: string; updated_at?: string;
    action?: string; history?: Array<Record<string, any>> };
};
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
  const [statusFilter, setStatusFilter] = useState<"open" | "closed" | "rejected">("open");
  const [reviewer, setReviewer] = useState("Demo Claims Handler");
  const [note, setNote] = useState("");
  const [override, setOverride] = useState("");
  const [approvalBusy, setApprovalBusy] = useState(false);
  const [activeView, setActiveView] = useState<"workspace" | "evaluation">("workspace");
  const [evaluation, setEvaluation] = useState<any>(null);
  const [evaluationLoading, setEvaluationLoading] = useState(false);
  const [evaluationError, setEvaluationError] = useState("");
  const [liveEvaluation, setLiveEvaluation] = useState<any>(null);
  const [runTelemetry, setRunTelemetry] = useState<any>(null);
  const [budgetConfig, setBudgetConfig] = useState<any>({ max_cost_usd_per_claim: 0.02, input_cost_per_1m: 0.15, output_cost_per_1m: 0.60, model: "gpt-4o-mini" });
  const abortRef = useRef<AbortController | null>(null);

  const counts = useMemo(() => ({
    open: claims.filter(c => c.status === "open").length,
    closed: claims.filter(c => c.status === "closed").length,
    rejected: claims.filter(c => c.status === "rejected").length,
  }), [claims]);
  const filtered = useMemo(() => claims.filter(c => c.status === statusFilter &&
    (product === "ALL" || c.product === product) &&
    `${c.claim_id} ${c.product} ${c.claim_type}`.toLowerCase().includes(query.toLowerCase())
  ), [claims, product, query, statusFilter]);

  async function loadEvaluation() {
    setEvaluationLoading(true); setEvaluationError("");
    try {
      const response = await fetch(`${API}/evaluation/results`);
      if (!response.ok) throw new Error(`Evaluation API returned HTTP ${response.status}: ${await response.text()}`);
      setEvaluation(await response.json());
    } catch (e) { setEvaluationError(e instanceof Error ? e.message : "Unable to load evaluation results."); }
    finally { setEvaluationLoading(false); }
  }

  async function runLiveEvaluation() {
    setEvaluationLoading(true); setEvaluationError(""); setLiveEvaluation(null);
    try {
      const response = await fetch(`${API}/evaluation/run`, { method: "POST" });
      if (!response.ok) throw new Error(`Live evaluation returned HTTP ${response.status}: ${await response.text()}`);
      setLiveEvaluation(await response.json());
    } catch (e) { setEvaluationError(e instanceof Error ? e.message : "Live evaluation failed."); }
    finally { setEvaluationLoading(false); }
  }

  function showEvaluation() {
    setActiveView("evaluation");
    void loadEvaluation();
  }

  async function loadClaims() {
    setLoadingClaims(true); setError("");
    try {
      const r = await fetch(`${API}/claims?status=all`);
      if (!r.ok) throw new Error(`Claims API returned HTTP ${r.status}: ${await r.text()}`);
      const data = await r.json();
      const rows: Claim[] = Array.isArray(data) ? data : Array.isArray(data?.result) ? data.result : [];
      setClaims(rows);
      if (selected) setSelected(rows.find(x => x.claim_id === selected.claim_id) || null);
    } catch (e) { setError(e instanceof Error ? e.message : "Unable to load claims."); }
    finally { setLoadingClaims(false); }
  }

  useEffect(() => {
    void loadClaims();
    fetch(`${API}/metrics`).then(r => { if (!r.ok) throw new Error("Metrics unavailable"); return r.json(); })
      .then(setBudgetConfig).catch(() => undefined);
    return () => abortRef.current?.abort();
  }, []);

  async function openClaim(c: Claim) {
    // Stop any previous claim's stream and clear its execution telemetry.
    abortRef.current?.abort();
    setBusy(false);
    setRunTelemetry(null);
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
    setBusy(true); setEvents([]); setResult(null); setThread(""); setError(""); setRunTelemetry(null);
    try {
      const r = await fetch(`${API}/claims/${selected.claim_id}/triage`, { method: "POST", headers: { Accept: "text/event-stream" }, signal: controller.signal });
      if (!r.ok) throw new Error(`Triage API returned HTTP ${r.status}: ${await r.text()}`);
      await readSSE(r, (name, data) => {
        const message = data.node ? data.node.replaceAll("_", " ") : data.message || data.decision || data.status || name;
        setEvents(old => [...old, { type: name, message, data }]);
        if (name === "decision") setResult(data);
        if (name === "done" && data.telemetry) setRunTelemetry(data.telemetry);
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
    if ((action === "edit" || action === "reject") && !note.trim()) {
      setError(action === "reject" ? "A rejection note is required." : "An edited payout requires an explanatory note."); return;
    }
    if (action === "edit" && (override.trim() === "" || !Number.isFinite(Number(override)))) {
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
      await loadClaims();
    } catch (e) { setError(e instanceof Error ? e.message : "Approval failed."); }
    finally { setApprovalBusy(false); }
  }

  const statusIcon = (decision?: string) => decision === "REFER_SIU" ? <ShieldAlert /> : decision === "COVERED" ? <CheckCircle2 /> : decision === "NOT_COVERED" ? <XCircle /> : <FileText />;

  return <div className="app-shell">
    <aside className="sidebar">
      <div className="brand"><div className="brand-mark"><ShieldCheck size={23}/></div><div><strong>ClaimSense</strong><span>ASTER GENERAL INSURANCE</span></div></div>
      <button className={`nav-item ${activeView === "workspace" ? "active" : ""}`} onClick={() => setActiveView("workspace")}><Activity size={17}/> Claims workspace</button>
      <button className={`nav-item ${activeView === "evaluation" ? "active" : ""}`} onClick={showEvaluation}><ClipboardCheck size={17}/> Evaluation results</button>
      <div className="service-state"><i/> Agent services online</div>
      <div className="sidebar-bottom"><span>AGI · CLAIMS OPERATIONS</span><small>Agentic triage environment</small></div>
    </aside>

    <main className="main-content">
      <header className="page-header"><div><div className="eyebrow">CLAIMS OPERATIONS <span>/</span> WORKSPACE</div><h1>Claims triage</h1><p>Review open claims and inspect explainable agent recommendations.</p></div><div className="handler"><div className="handler-avatar">CH</div><div><b>Claims Handler</b><small>Demo access</small></div></div></header>

      {activeView === "evaluation" ? <section className="surface evaluation-panel">
        <div className="panel-heading"><div><div className="section-kicker">QUALITY ASSURANCE / GOLDEN SET</div><h2>Evaluation results</h2><p>Dataset integrity checks and per-claim live agent results against labelled ground truth.</p></div><div style={{display:"flex",gap:8}}><button className="icon-button" onClick={loadEvaluation} disabled={evaluationLoading} title="Refresh dataset checks"><RefreshCw size={17}/></button><button className="primary-button" onClick={runLiveEvaluation} disabled={evaluationLoading}>Run live agent evaluation</button></div></div>
        {evaluationLoading ? <div className="detail-loading"><LoaderCircle className="spin"/> Running evaluation checks…</div> : evaluationError ? <div className="error-banner"><AlertTriangle size={17}/>{evaluationError}<button onClick={loadEvaluation}>Retry</button></div> : evaluation && <>
          <div className="evaluation-summary-grid">
            <div className="evaluation-score-card"><span>Ground-truth file integrity</span><strong>{evaluation.self_test.exact_match.accuracy.toFixed(2)}%</strong><b className={evaluation.self_test_passed ? "eval-pass" : "eval-fail"}>{evaluation.self_test_passed ? "PASS · Expected 100%" : "FAIL · Expected 100%"}</b><small>Sanity check only; not agent accuracy</small></div>
            <div className="evaluation-score-card"><span>Golden-set alignment</span><strong>{evaluation.golden_set_validation.exact_match.accuracy.toFixed(2)}%</strong><b className={evaluation.golden_set_passed ? "eval-pass" : "eval-fail"}>{evaluation.golden_set_passed ? "PASS · Matches ground truth" : "FAIL · Differences found"}</b><small>{evaluation.golden_set_validation.matched_claim_ids} matching IDs; not live execution</small></div>
            <div className="evaluation-score-card"><span>Labelled dataset records</span><strong>{evaluation.self_test.expected_cases}</strong><b className="eval-pass">Loaded from ground_truth.jsonl</b><small>Evaluation-only labelled cases</small></div>
          </div>
          {liveEvaluation && <div className="evaluation-section"><div className="evaluation-section-title"><Sparkles size={17}/><h3>Live LangGraph agent vs ground truth</h3></div><p>Each labelled claim is executed by the live agent. A claim passes only when all scored fields match the expected record. MCP writes are suppressed.</p><div className="evaluation-summary-grid"><div className="evaluation-score-card"><span>Exact-match accuracy</span><strong>{liveEvaluation.live_agent_score.exact_match.accuracy.toFixed(2)}%</strong><small>{liveEvaluation.live_agent_score.exact_match.correct} / {liveEvaluation.live_agent_score.exact_match.total} exact matches</small></div><div className="evaluation-score-card"><span>Claims passed</span><strong className="eval-pass">{liveEvaluation.summary?.passed ?? 0}</strong><small>All scored fields matched</small></div><div className="evaluation-score-card"><span>Claims failed</span><strong className="eval-fail">{liveEvaluation.summary?.failed ?? liveEvaluation.errors?.length ?? 0}</strong><small>Mismatch or execution error</small></div></div><div className="evaluation-summary-grid"><div className="evaluation-score-card"><span>Total API cost</span><strong>${Number(liveEvaluation.metrics?.cost_usd?.total ?? 0).toFixed(5)}</strong><small>Across {liveEvaluation.summary?.total ?? 0} claims</small></div><div className="evaluation-score-card"><span>Average cost / claim</span><strong>${Number(liveEvaluation.metrics?.cost_usd?.average_per_claim ?? 0).toFixed(6)}</strong><small>Limit ${Number(liveEvaluation.metrics?.cost_usd?.budget_limit_per_claim_usd ?? 0.02).toFixed(4)} per claim</small></div><div className="evaluation-score-card"><span>Claims over budget</span><strong className={Number(liveEvaluation.metrics?.cost_usd?.claims_over_budget ?? 0) ? "eval-fail" : "eval-pass"}>{liveEvaluation.metrics?.cost_usd?.claims_over_budget ?? 0}</strong><small>Maximum observed ${Number(liveEvaluation.metrics?.cost_usd?.max_per_claim ?? 0).toFixed(6)}</small></div></div><div className="evaluation-table-wrap"><table className="evaluation-table"><thead><tr><th>Claim ID</th><th>Status</th><th>Expected</th><th>Agent result</th><th>Failed fields / error</th><th>Latency</th><th>Tokens</th><th>API cost (USD)</th><th>Budget</th></tr></thead><tbody>{(liveEvaluation.per_claim_results ?? []).map((item: any)=><tr key={item.claim_id}><td style={{whiteSpace:"nowrap",fontWeight:650}}>{item.claim_id}</td><td><span className={item.status === "PASS" ? "eval-pass" : "eval-fail"}>{item.status}</span></td><td>{item.expected?.decision ?? "—"}<br/><small>₹{item.expected?.payout_amount ?? 0}</small></td><td>{item.actual?.decision ?? "ERROR"}<br/><small>₹{item.actual?.payout_amount ?? 0}</small></td><td style={{textTransform:"none",minWidth:170}}>{item.error ? item.error : item.failed_fields?.length ? item.failed_fields.join(", ") : "All fields matched"}</td><td>{Number(item.latency_ms ?? 0).toFixed(0)} ms</td><td>{item.total_tokens ?? 0}</td><td>${Number(item.cost_usd ?? 0).toFixed(6)}</td><td>{item.budget_exceeded ? "EXCEEDED" : "WITHIN"}</td></tr>)}</tbody></table></div>{liveEvaluation.errors?.length > 0 && <div className="error-banner">{liveEvaluation.errors.length} claim(s) had agent execution errors. Their individual error details appear in the claim results above.</div>}<details style={{marginTop:14}}><summary style={{cursor:"pointer",fontWeight:650}}>View metric breakdown</summary><div className="evaluation-table-wrap"><table className="evaluation-table"><thead><tr><th>Metric</th><th>Correct</th><th>Total</th><th>Accuracy</th></tr></thead><tbody>{Object.entries(liveEvaluation.live_agent_score.fields).map(([name,metric]: any)=><tr key={name}><td>{name.replaceAll("_"," ")}</td><td>{metric.correct}</td><td>{metric.total}</td><td>{metric.accuracy.toFixed(2)}%</td></tr>)}</tbody></table></div></details></div>}
          <div className="evaluation-section"><div className="evaluation-section-title"><BarChart3 size={17}/><h3>Decision distribution</h3></div><div className="evaluation-distribution">{Object.entries(evaluation.self_test.decision_distribution).map(([name,count]: any)=><div key={name}><span>{name.replaceAll("_"," ")}</span><b>{count}</b><i><em style={{width:`${evaluation.self_test.expected_cases ? count / evaluation.self_test.expected_cases * 100 : 0}%`}}/></i></div>)}</div></div>
          <div className="evaluation-footnote"><ShieldCheck size={16}/><span>{evaluation.acceptance} Self-test: {evaluation.self_test.exact_match.correct}/{evaluation.self_test.exact_match.total} exact records matched.</span></div>
          {(evaluation.self_test.missing_claim_ids.length > 0 || evaluation.self_test.unexpected_claim_ids.length > 0 || !evaluation.golden_set_passed) && <div className="error-banner"><AlertTriangle size={17}/> Golden-set validation found missing, unexpected or mismatched records. Review the dataset before relying on the score.</div>}
        </>}
      </section> : <>
      <section className="metric-grid">
        <div className="metric-card"><div className="metric-label">Open claims <span className="metric-icon blue"><FileText size={16}/></span></div><strong>{loadingClaims ? "—" : counts.open}</strong><small>Awaiting triage</small></div>
        <div className="metric-card"><div className="metric-label">Closed claims <span className="metric-icon green"><CheckCircle2 size={16}/></span></div><strong>{loadingClaims ? "—" : counts.closed}</strong><small>Approved and recorded</small></div>
        <div className="metric-card"><div className="metric-label">Rejected claims <span className="metric-icon violet"><XCircle size={16}/></span></div><strong>{loadingClaims ? "—" : counts.rejected}</strong><small>Handler rejected</small></div>
        <div className="metric-card"><div className="metric-label">AI workflow <span className="metric-icon violet"><Sparkles size={16}/></span></div><strong>LangGraph</strong><small>Stateful orchestration</small></div>
        <div className="metric-card"><div className="metric-label">Decision control <span className="metric-icon green"><ShieldCheck size={16}/></span></div><strong>Human-led</strong><small>Approval for coverage decisions</small></div>
      </section>

      {error && <div className="error-banner"><AlertTriangle size={17}/><span>{error}</span><button onClick={() => setError("")} aria-label="Dismiss error"><XCircle size={16}/></button></div>}

      <div className="workspace-grid">
        <section className="surface queue-panel">
          <div className="panel-heading"><div><div className="section-kicker">CLAIMS REGISTER</div><h2>{statusFilter[0].toUpperCase()+statusFilter.slice(1)} claims</h2><p>Approval history is saved and retained after refresh.</p></div><button className="icon-button" onClick={loadClaims} title="Refresh claims" disabled={loadingClaims}><RefreshCw size={17}/></button></div>
          <div className="status-tabs">
            <button className={statusFilter === "open" ? "active" : ""} onClick={() => setStatusFilter("open")}>Open <b>{counts.open}</b></button>
            <button className={statusFilter === "closed" ? "active" : ""} onClick={() => setStatusFilter("closed")}>Closed <b>{counts.closed}</b></button>
            <button className={statusFilter === "rejected" ? "active" : ""} onClick={() => setStatusFilter("rejected")}>Rejected <b>{counts.rejected}</b></button>
          </div>
          <div className="queue-tools"><div className="search-box"><Search size={16}/><input value={query} onChange={e => setQuery(e.target.value)} placeholder="Search claim ID or type"/></div><div className="filter-box"><Filter size={15}/><select value={product} onChange={e => setProduct(e.target.value)}><option value="ALL">All products</option><option value="MOTOR">Motor</option><option value="HOME">Home</option><option value="TRAVEL">Travel</option></select></div></div>
          <div className="queue-count">Showing <b>{filtered.length}</b> of {counts[statusFilter]} {statusFilter} claims</div>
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
            {selected && <div className="run-actions">{selected.status !== "open" ? <span className={`claim-status ${selected.status}`}>{selected.status.toUpperCase()}</span> : busy ? <button className="button-quiet" onClick={stopTriage}>Stop run</button> : <button className="button-primary" onClick={runTriage}><Sparkles size={15}/> {result ? "Run again" : "Start triage"}</button>}</div>}
          </div>
          {!selected ? <div className="empty-assessment"><div className="empty-icon"><FileText size={25}/></div><h3>No claim selected</h3><p>Select a claim from the queue to inspect evidence and start the LangGraph workflow.</p></div> : <>
            {loadingDetail ? <div className="detail-loading"><LoaderCircle className="spin"/> Loading claim details…</div> : detail && <>
              <div className="claim-overview"><div><span className="overview-label">PRODUCT</span><b>{selected.product}</b></div><div><span className="overview-label">CLAIM TYPE</span><b>{selected.claim_type.replaceAll("_", " ")}</b></div><div><span className="overview-label">CLAIMED AMOUNT</span><b>{money(selected.claimed_amount)}</b></div><div><span className="overview-label">INCIDENT DATE</span><b>{selected.incident_date || detail.incident_date || "Not supplied"}</b></div></div>
              <section className={`cost-budget-card ${runTelemetry?.budget_exceeded ? "over-budget" : ""}`} aria-label="Per-claim AI cost budget">
                <div className="cost-budget-heading"><div className="cost-budget-icon"><BarChart3 size={17}/></div><div><span className="section-kicker">AI USAGE CONTROL</span><h3>Run triage cost budget</h3><p>Per-claim LLM spend limit and live execution usage</p></div><span className={`budget-state ${runTelemetry ? (runTelemetry.budget_exceeded ? "exceeded" : "within") : "configured"}`}>{runTelemetry?.budget_status || "CONFIGURED"}</span></div>
                <div className="cost-budget-grid">
                  <div><span>Maximum per claim</span><strong>${Number(runTelemetry?.max_cost_usd_per_claim ?? budgetConfig.max_cost_usd_per_claim ?? 0.02).toFixed(4)}</strong><small>Hard execution limit</small></div>
                  <div><span>Current run cost</span><strong>${Number(runTelemetry?.cost_usd ?? 0).toFixed(6)}</strong><small>{runTelemetry ? "Provider token usage" : "Shown after triage completes"}</small></div>
                  <div><span>Budget remaining</span><strong>${Math.max(0, Number(runTelemetry?.max_cost_usd_per_claim ?? budgetConfig.max_cost_usd_per_claim ?? 0.02) - Number(runTelemetry?.cost_usd ?? 0)).toFixed(6)}</strong><small>{runTelemetry ? "Remaining for this claim" : "Full budget available"}</small></div>
                  <div><span>Token usage</span><strong>{Number(runTelemetry?.total_tokens ?? 0).toLocaleString()}</strong><small>{Number(runTelemetry?.prompt_tokens ?? 0).toLocaleString()} input · {Number(runTelemetry?.completion_tokens ?? 0).toLocaleString()} output</small></div>
                </div>
                <div className="budget-meter"><i style={{width: `${Math.min(100, (Number(runTelemetry?.cost_usd ?? 0) / Math.max(Number(runTelemetry?.max_cost_usd_per_claim ?? budgetConfig.max_cost_usd_per_claim ?? 0.02), 0.0000001)) * 100)}%`}} /></div>
                <div className="budget-foot"><span>Model: <b>{budgetConfig.model || "gpt-4o-mini"}</b></span><span>Input: <b>${Number(budgetConfig.input_cost_per_1m ?? 0.15).toFixed(3)} / 1M</b></span><span>Output: <b>${Number(budgetConfig.output_cost_per_1m ?? 0.60).toFixed(3)} / 1M</b></span></div>
                {runTelemetry?.budget_exceeded && <div className="budget-warning"><AlertTriangle size={15}/> Budget exceeded. Downstream MCP writes are blocked for this run.</div>}
              </section>
              <div className="evidence-card"><div className="card-title"><FileText size={16}/> Claimant statement <span className="safe-tag">PII redacted</span></div><p>{detail.claimant_statement || "No claimant statement supplied."}</p></div>
              <div className="evidence-card compact-evidence"><div className="card-title">Documents received</div><div className="document-tags">{(detail.documents_received || []).length ? detail.documents_received.map((d: string) => <span key={d}><CheckCircle2 size={12}/>{d.replaceAll("_", " ")}</span>) : <span>No documents listed</span>}</div></div>
              {selected.status !== "open" && <div className={`lifecycle-detail-card ${selected.status}`}>
                <div className="lifecycle-detail-heading"><div><span className="section-kicker">CLAIM LIFECYCLE RECORD</span><h3>{selected.status === "closed" ? "Approved and closed" : "Recommendation rejected"}</h3></div><span className={`claim-status ${selected.status}`}>{selected.status.toUpperCase()}</span></div>
                <div className="lifecycle-detail-grid">
                  <div><span>Agent decision</span><b>{selected.lifecycle?.decision || "Not recorded"}</b></div>
                  <div><span>{selected.status === "rejected" ? "Proposed payout (not issued)" : "Approved payout"}</span><b>{money(selected.lifecycle?.payout_amount ?? 0)}</b></div>
                  <div><span>Policy clause</span><b>{selected.lifecycle?.primary_clause || "Not recorded"}</b></div>
                  <div><span>Reviewed by</span><b>{selected.lifecycle?.reviewer || "Not recorded"}</b></div>
                  <div><span>Recorded at</span><b>{selected.lifecycle?.recorded_at ? new Date(selected.lifecycle.recorded_at).toLocaleString() : selected.lifecycle?.updated_at ? new Date(selected.lifecycle.updated_at).toLocaleString() : "Not recorded"}</b></div>
                  <div><span>Review action</span><b>{selected.lifecycle?.action || selected.status}</b></div>
                </div>
                <div className="lifecycle-note"><span>Handler notes</span><p>{selected.lifecycle?.note?.trim() || "No review note was provided."}</p></div>
                {selected.lifecycle?.history?.length > 0 && <div className="lifecycle-history"><b>Status history</b>{selected.lifecycle.history.map((h: any, i: number) => <div key={i}><span>{h.status}</span><span>{h.decision || ""}</span><time>{h.updated_at ? new Date(h.updated_at).toLocaleString() : ""}</time></div>)}</div>}
              </div>}
            </>}

            <div className="execution-section"><div className="execution-title"><div><Activity size={17}/><b>Live agent execution</b></div><span className={busy ? "running-label" : "idle-label"}>{busy ? <><i/> RUNNING</> : events.length ? "RUN COMPLETE" : "READY"}</span></div>
              {runTelemetry && <div className="run-telemetry"><div><span>Token usage</span><b>{Number(runTelemetry.total_tokens || 0).toLocaleString()}</b><small>{Number(runTelemetry.prompt_tokens || 0).toLocaleString()} input · {Number(runTelemetry.completion_tokens || 0).toLocaleString()} output</small></div><div><span>Estimated API cost</span><b>${Number(runTelemetry.cost_usd || 0).toFixed(6)}</b><small>Limit ${Number(runTelemetry.max_cost_usd_per_claim ?? 0.02).toFixed(4)} · {runTelemetry.budget_status || "WITHIN_BUDGET"}</small></div><div><span>Latency</span><b>{Number(runTelemetry.latency_ms || 0).toLocaleString()} ms</b><small>End-to-end agent run</small></div><div><span>Retrieval model</span><b>{runTelemetry.retrieval_model || "Not reported"}</b><small>Policy clause retrieval</small></div></div>}
              {!events.length ? <div className="execution-empty"><Clock3 size={17}/> Execution events will appear here when triage starts.</div> : <div className="event-list">{events.map((ev, i) => <div className={`execution-event ${ev.type}`} key={i}><span className="event-marker">{ev.type === "decision" ? <CheckCircle2 size={13}/> : ev.type === "error" ? <AlertTriangle size={13}/> : <span/>}</span><div><b>{ev.type.replaceAll("_", " ")}</b><span>{ev.message}</span></div></div>)}</div>}
            </div>

            {result && <div className={`decision-card ${String(result.decision).toLowerCase()}`}><div className="decision-top"><div className="decision-heading">{statusIcon(result.decision)}<div><span>AGENT RECOMMENDATION</span><h3>{result.decision?.replaceAll("_", " ")}</h3></div></div><span className="clause-pill">{result.primary_clause}</span></div><p className="decision-rationale">{result.rationale}</p>
              <div className="decision-facts">{result.payout_amount > 0 && <div><span>Recommended payout</span><b>{money(result.payout_amount)}</b></div>}{result.missing_documents?.length > 0 && <div><span>Missing documents</span><b>{result.missing_documents.join(", ")}</b></div>}{result.fraud_indicators?.length > 0 && <div><span>Fraud indicators</span><b>{result.fraud_indicators.join(", ")}</b></div>}</div>
              <div className="citations"><b>Policy citations</b>{(result.cited_clauses || []).map((c: string) => <span key={c}>{c}</span>)}</div>
              {result.decision === "REFER_SIU" && <div className="route-notice"><ShieldAlert size={17}/><div><b>SIU referral path</b><span>This claim is routed to the Special Investigations Unit. No payout is issued.</span></div></div>}
              {result.decision === "NEEDS_INFO" && <div className="route-notice info"><FileText size={17}/><div><b>Document request path</b><span>The missing-document request is recorded. No payout is issued.</span></div></div>}
              {result.approval_result && <div className="approval-complete"><CheckCircle2 size={16}/> Approval response received. {result.approval_result.execution_status || result.approval_result.status || "Action processed"}.</div>}
              {thread && (result.decision === "COVERED" || result.decision === "NOT_COVERED") && <div className="approval-card"><div className="approval-title"><ShieldCheck size={18}/><div><b>Handler approval required</b><span>Review the exact action before writing to the claims outbox.</span></div></div><label>Reviewer</label><input className="approval-input" value={reviewer} onChange={e => setReviewer(e.target.value)} /><label>Review note</label><textarea className="approval-input" value={note} onChange={e => setNote(e.target.value)} placeholder="Add a review note (required when editing or rejecting)" rows={2}/>
                {result.decision === "COVERED" && <><label>Optional payout override (INR)</label><input className="approval-input" type="number" min="0" value={override} onChange={e => setOverride(e.target.value)} placeholder={`Default: ${result.payout_amount}`}/></>}
                <div className="approval-actions"><button className="button-danger" disabled={approvalBusy} onClick={() => submitApproval("reject")}>Reject</button>{result.decision === "COVERED" && <button className="button-secondary" disabled={approvalBusy} onClick={() => submitApproval("edit")}>Approve edited amount</button>}<button className="button-primary" disabled={approvalBusy || !reviewer.trim()} onClick={() => submitApproval("approve")}>{approvalBusy ? "Submitting…" : "Approve recommendation"}</button></div>
              </div>}
            </div>}
          </>}
        </section>
      </div>
      </>}
      <footer><ShieldCheck size={15}/> Synthetic-data capstone <i/> No real payments or customer communications <span>ClaimSense · Claims Operations</span></footer>
    </main>
  </div>;
}
