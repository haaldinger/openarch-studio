import { useEffect, useRef, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { Cable, CheckCircle2, ChevronDown, Play, Square, RefreshCw } from "lucide-react";
import { ApiError, checkMCPConnection, listPersonas, runMCPTool, type MCPConnection, type MCPResult, type MCPComparison, type MCPTool } from "../api";
import { Modal } from "../components/Modal";
import { JsonViewer } from "../components/JsonViewer";
import { PersonaPicker } from "../components/PersonaPicker";
import { useSession } from "../session";
import type { Persona } from "../types";

function defaults(tool: MCPTool): Record<string, unknown> {
  const values: Record<string, unknown> = {};
  for (const [key, property] of Object.entries(tool.schema?.properties ?? {})) {
    if (property.default !== undefined) values[key] = property.default;
    else if (key === "query") values[key] = "SELECT * FROM SysFile WHERE sysver_isVersion IS NULL";
    else if (key === "id_or_path" || key === "folder") values[key] = "/";
  }
  return values;
}

interface Scenario {
  title: string;
  description: string;
  tool: string;
  args: Record<string, unknown>;
  /** Run as these two personas side by side (demo admins only). */
  compare?: [string, string];
}

// Ready-made runs against the demo data, so the playground shows something useful in one click.
// Limits stay small: the CLI cuts results above 16 KB, and full documents are large.
const SCENARIOS: Scenario[] = [
  { title: "Who is the agent?", description: "The identity and connection the agent runs with.", tool: "config_whoami", args: {} },
  { title: "Browse the Legal folder", description: "List a folder by its path, as you.", tool: "documents_list", args: { folder: "/Demo · Legal", limit: 10 } },
  { title: "Explore the story universe", description: "The synthetic characters behind the Graph page.", tool: "documents_list", args: { folder: "/Demo · Story Universe", limit: 5 } },
  { title: "Agent adds a note", description: "A write: OpenArch checks you may create in Sales.", tool: "documents_create", args: { parent: "/Demo · Sales", title: "Agent note: follow up with Contoso" } },
  { title: "Sam vs Erin, same question", description: "Both look for the 2027 plans: Erin also gets the bonus documents.", tool: "query", args: { query: "SELECT * FROM SysFile WHERE sys_title LIKE '%2027%' AND sysver_isVersion IS NULL ORDER BY sys_title", limit: 8 }, compare: ["sam", "erin"] },
  { title: "Who can find the contract?", description: "Henry (HR) and Fiona (Finance) look for the signed MSA.", tool: "query", args: { query: "SELECT * FROM SysFile WHERE sys_title = 'northwind-contoso-msa.md' AND sysver_isVersion IS NULL", limit: 5 }, compare: ["henry", "fiona"] },
];

function Result({ result }: { result: MCPResult }) {
  const record = result.data && typeof result.data === "object" ? result.data as Record<string, unknown> : null;
  const candidates = Array.isArray(record?.documents) ? record.documents : record?.sys_id ? [record] : null;
  const documents = candidates?.filter((item): item is Record<string, unknown> => item !== null && typeof item === "object") ?? null;
  const [view, setView] = useState<"documents" | "json" | "raw">(documents ? "documents" : "json");
  const [traceOpen, setTraceOpen] = useState(false);
  return (
    <section className="mcp-result" aria-label={`Result for ${result.caller}`}>
      <div className="mcp-result-head"><strong>{result.caller}</strong><span className={`tag ${result.outcome === "success" ? "native" : "model"}`}>{result.outcome}</span><span className="muted">{result.durationMs} ms</span></div>
      {result.truncated && <p role="status" className="form-error">Partial result. Reduce the page size and re-run.</p>}
      {documents && <div className="json-tabs result-view-tabs" role="tablist" aria-label="Result views">{(["documents", "json", "raw"] as const).map((mode) => <button type="button" key={mode} role="tab" aria-selected={view === mode} onClick={() => setView(mode)}>{mode === "documents" ? `Documents (${documents.length})` : mode === "json" ? "JSON" : "Raw"}</button>)}</div>}
      {documents && view === "documents" ? <div className="mcp-document-summary" role="tabpanel" aria-label="Documents">
        {documents.length === 0 ? <p className="muted">No documents returned on this page.</p> : documents.map((document, index) => {
          const id = typeof document.sys_id === "string" ? document.sys_id : "";
          return <div className="mcp-document-item" key={id || index}><div><strong>{String(document.sys_title ?? document.sys_name ?? "Untitled")}</strong><span className="muted">{String(document.sys_primaryType ?? "Document")}</span></div><div className="mcp-document-meta"><code>{id}</code>{result.documentIds.includes(id) && <Link to={`/documents/${id}`}>Open document</Link>}</div></div>;
        })}
      </div> : <JsonViewer value={result.data} text={result.text} mode={documents ? view as "json" | "raw" : undefined} onModeChange={documents ? setView : undefined} showTabs={!documents} filename={`${result.tool}-result.json`} />}
      {(!documents || view !== "documents") && <div className="mcp-document-links">{result.documentIds.map((id) => <Link key={id} to={`/documents/${id}`}>Open document · {id.slice(0, 8)}</Link>)}</div>}
      <details className="mcp-trace" open={traceOpen} onToggle={(event) => setTraceOpen(event.currentTarget.open)}><summary>Tool trace</summary>{traceOpen && <JsonViewer value={{ tool: result.tool, arguments: result.arguments, caller: result.caller, outcome: result.outcome, durationMs: result.durationMs }} filename={`${result.tool}-trace.json`} />}</details>
    </section>
  );
}

export function AgentsPage() {
  const { session, generation } = useSession();
  const [tab, setTab] = useState<"connections" | "playground">("connections");
  const [connection, setConnection] = useState<MCPConnection | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [toolName, setToolName] = useState("query");
  const [args, setArgs] = useState<Record<string, unknown>>({});
  const [picker, setPicker] = useState(false);
  const [filter, setFilter] = useState("");
  const [results, setResults] = useState<MCPResult[]>([]);
  const [comparison, setComparison] = useState<MCPComparison | null>(null);
  const [compare, setCompare] = useState(false);
  const [personas, setPersonas] = useState<Persona[]>([]);
  const [identities, setIdentities] = useState(["fiona", "erin"]);
  const [personaSide, setPersonaSide] = useState<number | null>(null);
  const controller = useRef<AbortController | null>(null);
  const searchRef = useRef<HTMLInputElement>(null);
  const enabledTools = connection?.tools.filter((tool) => tool.enabled) ?? [];
  const selected = enabledTools.find((tool) => tool.name === toolName);
  // Tools that change data run as one caller only; comparing personas would write twice.
  const writesData = toolName === "documents_create" || toolName === "documents_update";
  const comparing = compare && !writesData;

  useEffect(() => {
    controller.current?.abort();
    setConnection(null);
    setResults([]);
    setComparison(null);
    setError(null);
    setBusy(false);
    setPersonas([]);
    if (session.demoAdmin) listPersonas().then(setPersonas).catch(() => setPersonas([]));
    return () => controller.current?.abort();
  }, [generation, session.demoAdmin]);

  function cancel() {
    controller.current?.abort();
    setBusy(false);
  }

  async function check(): Promise<MCPConnection | null> {
    const abort = new AbortController();
    controller.current = abort;
    setBusy(true);
    setError(null);
    setConnection(null);
    setResults([]);
    setComparison(null);
    try {
      const fresh = await checkMCPConnection(abort.signal);
      if (abort.signal.aborted) return null;
      setConnection(fresh);
      const initial = fresh.tools.find((tool) => tool.enabled && tool.name === "query") ?? fresh.tools.find((tool) => tool.enabled);
      if (initial) { setToolName(initial.name); setArgs(defaults(initial)); }
      return fresh;
    } catch (failure) {
      if (!abort.signal.aborted) setError(failure instanceof ApiError ? failure.message : "Connection check failed");
      return null;
    } finally {
      if (!abort.signal.aborted) setBusy(false);
    }
  }

  function run(event: FormEvent) {
    event.preventDefault();
    if (!selected) return;
    void execute(toolName, args, comparing && session.demoAdmin ? identities : undefined);
  }

  async function runScenario(scenario: Scenario) {
    const live = connection ?? (await check());
    const tool = live?.tools.find((entry) => entry.enabled && entry.name === scenario.tool);
    if (!tool) {
      if (live) setError(`${scenario.tool} is not enabled in Studio`);
      return;
    }
    const values = { ...defaults(tool), ...scenario.args };
    setToolName(scenario.tool);
    setArgs(values);
    setCompare(Boolean(scenario.compare));
    if (scenario.compare) setIdentities(scenario.compare);
    await execute(scenario.tool, values, scenario.compare);
  }

  async function execute(tool: string, values: Record<string, unknown>, pair?: string[]) {
    const abort = new AbortController();
    controller.current = abort;
    setBusy(true);
    setError(null);
    setResults([]);
    setComparison(null);
    try {
      const result = await runMCPTool(tool, values, abort.signal, pair);
      if (abort.signal.aborted) return;
      if ("results" in result) { setResults(result.results); setComparison(result); }
      else setResults([result]);
    } catch (failure) {
      if (!abort.signal.aborted) setError(failure instanceof ApiError ? failure.message : "Tool execution failed");
    } finally {
      if (!abort.signal.aborted) setBusy(false);
    }
  }

  return (
    <div className="agents-page">
      <header className="agents-head"><h1>Agents</h1><span className="tag studio">Studio</span><span className="tag native">OpenArch CLI</span></header>
      <div className="segmented" role="tablist" aria-label="Agent views">
        <button className={tab === "connections" ? "seg active" : "seg"} role="tab" aria-selected={tab === "connections"} onClick={() => setTab("connections")}>Connections</button>
        <button className={tab === "playground" ? "seg active" : "seg"} role="tab" aria-selected={tab === "playground"} onClick={() => setTab("playground")}>Playground</button>
      </div>
      <div className="mcp-connection-bar">
        {connection ? <CheckCircle2 size={20} /> : <Cable size={20} />}
        <strong>{connection ? "Connected" : error ? "Unavailable" : "Not checked"}</strong>
        <span className="muted">{session.actingAs?.username ?? session.username}</span>
        <button className="btn-secondary" onClick={check} disabled={busy}><RefreshCw size={16} /> {busy && tab === "connections" ? "Checking" : "Check connection"}</button>
        {busy && <button className="btn-secondary" onClick={cancel}><Square size={16} /> Cancel</button>}
      </div>
      {error && <p role="alert" className="form-error">{error}</p>}
      {tab === "connections" && connection && <>
        <dl className="mcp-facts"><div><dt>Server</dt><dd>{connection.server}</dd></div><div><dt>Release</dt><dd>{connection.version}</dd></div><div><dt>Transport</dt><dd>{connection.transport}</dd></div><div><dt>Identity</dt><dd>{connection.caller}</dd></div></dl>
        <h2 className="mcp-section-title">Tools</h2>
        <div className="mcp-tool-ledger">{connection.tools.map((tool) => <div key={tool.name}><code>{tool.name}</code><span className={`tag ${tool.enabled ? "native" : "model"}`}>{tool.enabled ? "Enabled" : "Not enabled"}</span></div>)}</div>
      </>}
      {tab === "playground" && <>
        <section className="mcp-scenarios" aria-label="Scenarios">
          <h2 className="mcp-section-title">Try a scenario</h2>
          <div className="mcp-scenario-grid">
            {SCENARIOS.filter((scenario) => !scenario.compare || session.demoAdmin).map((scenario) => (
              <button key={scenario.title} type="button" className="mcp-scenario" disabled={busy} onClick={() => void runScenario(scenario)}>
                <strong>{scenario.title}</strong>
                <span>{scenario.description}</span>
              </button>
            ))}
          </div>
        </section>
        <form className="mcp-form" onSubmit={run}>
          <label className="mcp-field">Tool<button type="button" className="btn-secondary mcp-tool-button" onClick={() => { setFilter(""); setPicker(true); }} disabled={!connection || busy}>{toolName}<ChevronDown size={16} /></button></label>
          {Object.entries(selected?.schema?.properties ?? {}).map(([key, property]) => <label className="mcp-field" key={key}>{key}
            {key === "query" ? <textarea aria-label={key} value={String(args[key] ?? "")} maxLength={4096} disabled={busy} required onChange={(event) => setArgs({ ...args, [key]: event.target.value })} /> : <input aria-label={key} type={property.type === "integer" ? "number" : "text"} value={String(args[key] ?? "")} min={property.minimum} max={property.maximum} maxLength={256} disabled={busy} required={selected?.schema?.required?.includes(key)} onChange={(event) => setArgs({ ...args, [key]: property.type === "integer" ? Number(event.target.value) : event.target.value })} />}
          </label>)}
          {session.demoAdmin && <div className="mcp-compare-controls"><label><input type="checkbox" checked={comparing} disabled={busy || writesData} onChange={(event) => { setCompare(event.target.checked); setResults([]); setComparison(null); }} /> Compare personas</label>{writesData && <span className="muted"> Writes run as one persona.</span>}{comparing && identities.map((identity, index) => <button key={index} type="button" className="btn-secondary" disabled={busy} onClick={() => setPersonaSide(index)}>{identity}<ChevronDown size={16} /></button>)}</div>}
          <div className="mcp-run-actions"><button className="btn-primary" type="submit" disabled={busy || !selected}><Play size={16} /> {busy ? "Running" : "Run"}</button>{busy && <button className="btn-secondary" type="button" onClick={cancel}><Square size={16} /> Cancel</button>}</div>
        </form>
        {comparison && (comparison.complete ? <div className="mcp-comparison-summary"><span>Left page only: {comparison.onlyLeft.length}</span><span>Shared on these pages: {comparison.both.length}</span><span>Right page only: {comparison.onlyRight.length}</span></div> : <p role="status" className="form-error">Comparison incomplete. Reduce the page size or resolve the failed request and re-run.</p>)}
        <div className={results.length === 2 ? "mcp-results compare" : "mcp-results"}>{results.map((result, index) => <Result key={`${result.caller}-${index}`} result={result} />)}</div>
      </>}
      <Modal open={picker} title="Choose tool" onClose={() => setPicker(false)} initialFocusRef={searchRef}>
        <input ref={searchRef} className="modal-input" type="search" aria-label="Search tools" placeholder="Search tools" value={filter} onChange={(event) => setFilter(event.target.value)} />
        <ul className="persona-list">{enabledTools.filter((tool) => tool.name.includes(filter.toLowerCase())).map((tool) => <li key={tool.name}><button className="persona-row" onClick={() => { setToolName(tool.name); setArgs(defaults(tool)); setResults([]); setComparison(null); setPicker(false); }}><span className="persona-name">{tool.name}</span></button></li>)}</ul>
      </Modal>
      <PersonaPicker open={personaSide !== null} onClose={() => setPersonaSide(null)} current={identities[personaSide ?? 0]} personas={personas} onPick={(username) => { setIdentities(identities.map((value, index) => index === personaSide ? username : value)); setResults([]); setComparison(null); setPersonaSide(null); }} />
    </div>
  );
}