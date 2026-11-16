import { useState } from "react";
import { Check, Copy, Download, ListCollapse, ListTree } from "lucide-react";

function matches(value: unknown, name: string, filter: string): boolean {
  if (!filter || name.toLowerCase().includes(filter)) return true;
  if (value !== null && typeof value === "object") {
    return Object.entries(value).some(([key, child]) => matches(child, key, filter));
  }
  return String(value).toLowerCase().includes(filter);
}

function JsonNode({ name, value, filter, expanded, depth = 0 }: {
  name: string;
  value: unknown;
  filter: string;
  expanded: boolean | null;
  depth?: number;
}) {
  if (value !== null && typeof value === "object") {
    const entries = Object.entries(value);
    const array = Array.isArray(value);
    const childFilter = filter && name.toLowerCase().includes(filter) ? "" : filter;
    return <details className="json-branch" open={filter ? true : expanded ?? depth === 0}>
      <summary><span className="json-key">{name}</span><span className="json-count">{array ? `[${entries.length}]` : `{${entries.length}}`}</span></summary>
      <div className="json-children">{entries.filter(([key, child]) => matches(child, key, childFilter)).map(([key, child]) => <JsonNode key={key} name={key} value={child} filter={childFilter} expanded={childFilter !== filter ? true : expanded} depth={depth + 1} />)}{entries.length === 0 && <span className="json-empty">Empty {array ? "array" : "object"}</span>}</div>
    </details>;
  }
  const kind = value === null ? "null" : typeof value;
  return <div className="json-leaf"><span className="json-key">{name}</span><span className="json-colon">:</span><span className={`json-value json-${kind}`}>{JSON.stringify(value) ?? "null"}</span></div>;
}

export function JsonViewer({ value, text = "", filename = "mcp-result.json", mode, onModeChange, showTabs = true }: {
  value: unknown;
  text?: string;
  filename?: string;
  mode?: "json" | "raw";
  onModeChange?: (mode: "json" | "raw") => void;
  showTabs?: boolean;
}) {
  const structured = !(value == null && text);
  const [ownMode, setOwnMode] = useState<"json" | "raw">(structured ? "json" : "raw");
  const [filter, setFilter] = useState("");
  const [expanded, setExpanded] = useState<boolean | null>(null);
  const [revision, setRevision] = useState(0);
  const [copyState, setCopyState] = useState<"idle" | "copied" | "failed">("idle");
  const activeMode = mode ?? ownMode;
  const raw = structured ? JSON.stringify(value, null, 2) ?? "null" : text;
  const needle = filter.trim().toLowerCase();

  function switchMode(next: "json" | "raw") {
    setOwnMode(next);
    onModeChange?.(next);
  }

  async function copy() {
    try {
      await navigator.clipboard.writeText(raw);
      setCopyState("copied");
    } catch {
      setCopyState("failed");
    }
  }

  function download() {
    const url = URL.createObjectURL(new Blob([raw], { type: structured ? "application/json" : "text/plain" }));
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = structured ? filename : filename.replace(/\.json$/, ".txt");
    anchor.click();
    URL.revokeObjectURL(url);
  }

  return <div className="json-viewer">
    <div className="json-toolbar">
      {showTabs && <div role="tablist" aria-label="Payload views" className="json-tabs">
        <button type="button" role="tab" aria-selected={activeMode === "json"} disabled={!structured} onClick={() => switchMode("json")}>JSON</button>
        <button type="button" role="tab" aria-selected={activeMode === "raw"} onClick={() => switchMode("raw")}>Raw</button>
      </div>}
      <div className="json-actions">
        {activeMode === "json" && <><button type="button" title="Expand all" aria-label="Expand all" onClick={() => { setExpanded(true); setRevision(revision + 1); }}><ListTree size={17} /></button><button type="button" title="Collapse all" aria-label="Collapse all" onClick={() => { setExpanded(false); setRevision(revision + 1); }}><ListCollapse size={17} /></button></>}
        <button type="button" title={copyState === "copied" ? "Copied" : "Copy JSON"} aria-label="Copy JSON" onClick={copy}>{copyState === "copied" ? <Check size={17} /> : <Copy size={17} />}</button>
        <button type="button" title="Download JSON" aria-label="Download JSON" onClick={download}><Download size={17} /></button>
      </div>
    </div>
    {copyState !== "idle" && <span className="json-copy-status" role="status">{copyState === "copied" ? "Copied" : "Copy unavailable. Download the payload instead."}</span>}
    {activeMode === "json" ? <>
      <input type="search" className="json-search" aria-label="Search JSON" placeholder="Find a key or value" value={filter} onChange={(event) => setFilter(event.target.value)} />
      <div className="json-tree" role="tabpanel" aria-label="JSON payload">{matches(value, "$", needle) ? <JsonNode key={revision} name="$" value={value} filter={needle} expanded={expanded} /> : <p className="json-empty">No matches</p>}</div>
    </> : <pre className="json-raw" role="tabpanel" aria-label="Raw payload">{raw}</pre>}
  </div>;
}