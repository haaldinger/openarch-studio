import { useCallback, useEffect, useState } from "react";
import { History } from "lucide-react";
import { Link } from "react-router-dom";
import { ApiError, listVersions, restoreVersion, saveVersion } from "../api";
import { useSession } from "../session";
import type { DocVersion } from "../types";
import { Modal } from "./Modal";

function when(iso: string | null): string {
  return iso ? new Date(iso).toLocaleString() : "";
}

/** Version history for one document, backed by OpenArch check-in and restore. */
export function VersionsPanel({ docId, onRestored }: { docId: string; onRestored: () => void }) {
  const { generation } = useSession();
  const [versions, setVersions] = useState<DocVersion[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [pending, setPending] = useState<DocVersion | null>(null);
  const [reindexing, setReindexing] = useState(false);

  const load = useCallback(() => {
    listVersions(docId)
      .then(setVersions)
      .catch(() => {
        setVersions([]);
        setError("Could not load versions.");
      });
  }, [docId, generation]);
  useEffect(load, [load]);

  async function run(action: () => Promise<unknown>, failure: string) {
    setBusy(true);
    setError(null);
    setReindexing(false);
    try {
      await action();
    } catch (err) {
      setError(err instanceof ApiError && err.message ? err.message : failure);
    } finally {
      setBusy(false);
    }
  }

  const save = () =>
    run(async () => {
      const { version } = await saveVersion(docId);
      setVersions((current) => [version, ...(current ?? [])]);
    }, "Could not save a version.");

  const restore = () =>
    run(async () => {
      if (!pending) return;
      const { jobId } = await restoreVersion(docId, pending.id);
      setPending(null);
      setReindexing(Boolean(jobId));
      onRestored();
    }, "Could not restore this version.");

  return (
    <div className="kv-panel">
      <p className="panel-attr">
        <span className="attr-owner">OpenArch</span> keeps a snapshot each time you save a version, and can roll the
        document back to any of them.
      </p>
      <div className="versions-head">
        <button type="button" className="btn-primary" disabled={busy} onClick={() => void save()}>
          <History size={15} /> Save version
        </button>
      </div>
      {error && (
        <p className="form-error" role="alert">
          {error}
        </p>
      )}
      {reindexing && (
        <p className="muted" role="status">
          Restored. Re-indexing for search — follow it in <Link to="/activity">Activity</Link>.
        </p>
      )}
      {versions && versions.length === 0 && !error && (
        <p className="muted">No versions yet. Save one to keep a restore point.</p>
      )}
      {versions && versions.length > 0 && (
        <ul className="versions" aria-label="Versions">
          {versions.map((v) => (
            <li key={v.id} className="version-row">
              <span className="version-label">{v.label}</span>
              <span className="version-meta">
                {when(v.created)}
                {v.createdBy ? ` · ${v.createdBy}` : ""}
              </span>
              <button type="button" className="btn-ghost" disabled={busy} onClick={() => setPending(v)}>
                Restore
              </button>
            </li>
          ))}
        </ul>
      )}

      <Modal
        open={pending !== null}
        title="Restore version"
        onClose={() => setPending(null)}
        footer={
          <>
            <button type="button" className="btn-ghost" onClick={() => setPending(null)}>
              Cancel
            </button>
            <button type="button" className="btn-primary" disabled={busy} onClick={() => void restore()}>
              Restore this version
            </button>
          </>
        }
      >
        <p>
          Replace the current document with version <strong>{pending?.label}</strong>? Anything changed since then is
          overwritten. Save a version first if you want to keep it.
        </p>
      </Modal>
    </div>
  );
}
