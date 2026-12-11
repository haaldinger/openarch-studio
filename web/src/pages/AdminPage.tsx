import { useCallback, useEffect, useState, type FormEvent } from "react";
import { PageIntro } from "../components/PageIntro";
import {
  ApiError,
  addVocabularyEntry,
  createVocabulary,
  deleteVocabulary,
  deleteVocabularyEntry,
  getContentModel,
  getPolicies,
  listVocabularies,
  listVocabularyEntries,
  type ContentModel,
} from "../api";
import { useSession } from "../session";

type Tab = "model" | "vocabularies" | "policies";
const TABS: { id: Tab; label: string }[] = [
  { id: "model", label: "Content model" },
  { id: "vocabularies", label: "Vocabularies" },
  { id: "policies", label: "Security policies" },
];

export function AdminPage() {
  const [tab, setTab] = useState<Tab>("model");
  return (
    <>
      <PageIntro
        eyebrow="OpenArch repository"
        title="Admin"
        lede="What this repository is made of: its content model, shared vocabularies and security policies — read straight from OpenArch, as you."
      />
      <div className="tabs" role="tablist">
        {TABS.map((t) => (
          <button
            key={t.id}
            role="tab"
            aria-selected={tab === t.id}
            className={tab === t.id ? "tab active" : "tab"}
            onClick={() => setTab(t.id)}
          >
            {t.label}
          </button>
        ))}
      </div>
      {tab === "model" && <ModelPanel />}
      {tab === "vocabularies" && <VocabulariesPanel />}
      {tab === "policies" && <PoliciesPanel />}
    </>
  );
}

function ModelPanel() {
  const { generation } = useSession();
  const [model, setModel] = useState<ContentModel | null>(null);
  const [open, setOpen] = useState<string | null>(null);
  const [error, setError] = useState(false);

  useEffect(() => {
    getContentModel().then(setModel).catch(() => setError(true));
  }, [generation]);

  if (error) return <p className="form-error" role="alert">Could not load the content model.</p>;
  if (!model) return <p className="muted">Loading…</p>;
  return (
    <div className="kv-panel">
      <p className="panel-attr">
        <span className="attr-owner">OpenArch</span> content model, version {model.version ?? "—"}: {model.types.length}{" "}
        document types and {model.mixins.length} mixins. Select a type to see every field it carries, including the
        ones it inherits.
      </p>
      <ul className="versions" aria-label="Document types">
        {model.types.map((type) => (
          <li key={type.name}>
            <button
              type="button"
              className="model-row"
              aria-expanded={open === type.name}
              onClick={() => setOpen(open === type.name ? null : type.name)}
            >
              <span className="version-label">{type.name}</span>
              <span className="version-meta">
                {type.extends ? `extends ${type.extends}` : "base type"}
                {type.mixins.length > 0 ? ` · mixins ${type.mixins.join(", ")}` : ""} · {type.fields.length} fields
              </span>
            </button>
            {open === type.name && (
              <dl className="model-fields">
                {type.fields.map((field) => (
                  <div key={field.name}>
                    <dt>{field.name}</dt>
                    <dd>{field.type}</dd>
                  </div>
                ))}
              </dl>
            )}
          </li>
        ))}
      </ul>
    </div>
  );
}

function VocabulariesPanel() {
  const { generation } = useSession();
  const [ids, setIds] = useState<string[] | null>(null);
  const [denied, setDenied] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [selected, setSelected] = useState<string | null>(null);
  const [entries, setEntries] = useState<{ key: string; label: string | null }[]>([]);
  const [newId, setNewId] = useState("");
  const [key, setKey] = useState("");
  const [label, setLabel] = useState("");

  const load = useCallback(() => {
    listVocabularies()
      .then((list) => {
        setIds(list);
        setDenied(false);
      })
      .catch((err) => {
        if (err instanceof ApiError && err.status === 403) setDenied(true);
        else setError("Could not load vocabularies.");
      });
  }, [generation]);
  useEffect(load, [load]);

  const loadEntries = useCallback((id: string) => {
    listVocabularyEntries(id).then(setEntries).catch(() => setEntries([]));
  }, []);

  async function attempt(action: () => Promise<unknown>, failure: string) {
    setError(null);
    try {
      await action();
    } catch (err) {
      setError(err instanceof ApiError && err.message && err.message !== "Bad Request" ? err.message : failure);
    }
  }

  const create = (event: FormEvent) => {
    event.preventDefault();
    if (!newId.trim()) return;
    void attempt(async () => {
      await createVocabulary(newId.trim());
      setNewId("");
      load();
    }, "Could not create the vocabulary.");
  };

  const addEntry = (event: FormEvent) => {
    event.preventDefault();
    if (!selected || !key.trim() || !label.trim()) return;
    void attempt(async () => {
      await addVocabularyEntry(selected, key.trim(), label.trim());
      setKey("");
      setLabel("");
      loadEntries(selected);
    }, "Could not add the entry.");
  };

  if (denied) {
    return (
      <div className="kv-panel">
        <p className="muted" role="status">
          Vocabularies need administrator rights. OpenArch refused this request for your current identity — switch to an
          administrator to manage them.
        </p>
      </div>
    );
  }

  return (
    <div className="kv-panel">
      <p className="panel-attr">
        <span className="attr-owner">OpenArch</span> vocabularies are shared lists of allowed values (regions, teams,
        statuses) that documents can be validated against.
      </p>
      <form className="admin-form" onSubmit={create}>
        <input aria-label="New vocabulary id" placeholder="e.g. regions" value={newId} onChange={(e) => setNewId(e.target.value)} />
        <button type="submit" className="btn-primary">Create vocabulary</button>
      </form>
      {error && <p className="form-error" role="alert">{error}</p>}
      {ids && ids.length === 0 && <p className="muted">No vocabularies yet.</p>}
      {ids && ids.length > 0 && (
        <ul className="versions" aria-label="Vocabularies">
          {ids.map((id) => (
            <li key={id}>
              <div className="version-row">
                <button
                  type="button"
                  className="model-row"
                  onClick={() => {
                    setSelected(id);
                    loadEntries(id);
                  }}
                >
                  <span className="version-label">{id}</span>
                </button>
                <button
                  type="button"
                  className="btn-ghost"
                  aria-label={`Delete ${id}`}
                  onClick={() =>
                    void attempt(async () => {
                      await deleteVocabulary(id);
                      if (selected === id) setSelected(null);
                      load();
                    }, "Could not delete the vocabulary.")
                  }
                >
                  Delete
                </button>
              </div>
              {selected === id && (
                <div className="vocab-entries">
                  {entries.length === 0 && <p className="muted">No entries yet.</p>}
                  {entries.map((entry) => (
                    <div className="vocab-entry" key={entry.key}>
                      <code>{entry.key}</code>
                      <span>{entry.label}</span>
                      <button
                        type="button"
                        className="btn-ghost"
                        aria-label={`Remove ${entry.key}`}
                        onClick={() =>
                          void attempt(async () => {
                            await deleteVocabularyEntry(id, entry.key);
                            loadEntries(id);
                          }, "Could not remove the entry.")
                        }
                      >
                        Remove
                      </button>
                    </div>
                  ))}
                  <form className="admin-form" onSubmit={addEntry}>
                    <input aria-label="Entry key" placeholder="key" value={key} onChange={(e) => setKey(e.target.value)} />
                    <input aria-label="Entry label" placeholder="label" value={label} onChange={(e) => setLabel(e.target.value)} />
                    <button type="submit" className="btn-ghost">Add entry</button>
                  </form>
                </div>
              )}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

function PoliciesPanel() {
  const { generation } = useSession();
  const [policies, setPolicies] = useState<{ name: string }[] | null>(null);
  const [version, setVersion] = useState<number | null>(null);
  const [error, setError] = useState(false);

  useEffect(() => {
    getPolicies()
      .then((r) => {
        setPolicies(r.policies);
        setVersion(r.version);
      })
      .catch(() => setError(true));
  }, [generation]);

  if (error) return <p className="form-error" role="alert">Could not load security policies.</p>;
  if (!policies) return <p className="muted">Loading…</p>;
  return (
    <div className="kv-panel">
      <p className="panel-attr">
        <span className="attr-owner">OpenArch</span> security policies (version {version ?? "—"}) are repository-wide
        rules that sit on top of per-document ACLs.
      </p>
      {policies.length === 0 ? (
        <p className="muted">No security policies are defined. Access is governed by document and folder ACLs alone.</p>
      ) : (
        <ul className="versions" aria-label="Security policies">
          {policies.map((p) => (
            <li key={p.name} className="version-row">
              <span className="version-label">{p.name}</span>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
