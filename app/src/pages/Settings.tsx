/** Settings / Status — shows live state of every subsystem so we can verify
 *  end-to-end. Phase 1 also exposes the scheduler with manual run-now buttons
 *  so we can prove the background loop works. */
import { useEffect, useState } from "react";
import { api, SystemStatus, SchedulerJob } from "../api";

export default function Settings() {
  const [status, setStatus] = useState<SystemStatus | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [running, setRunning] = useState<string | null>(null);

  async function refresh() {
    setLoading(true);
    setError(null);
    try {
      const s = await api.systemStatus();
      setStatus(s);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setLoading(false);
    }
  }

  async function runJob(id: string) {
    setRunning(id);
    try {
      await api.runJob(id);
      // Brief pause so the job has a chance to log before we refresh.
      await new Promise((r) => setTimeout(r, 500));
      await refresh();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setRunning(null);
    }
  }

  useEffect(() => {
    refresh();
    const t = setInterval(refresh, 10_000);
    return () => clearInterval(t);
  }, []);

  return (
    <>
      <div className="panel">
        <div className="panel-header">
          <span className="title">System status</span>
          <button onClick={refresh} disabled={loading}>
            {loading ? "refreshing…" : "refresh"}
          </button>
        </div>
        <div className="panel-body">
          {error && (
            <div className="status-card bad">
              <h3>
                <span className="dot" /> Backend unreachable
              </h3>
              <pre>{error}</pre>
            </div>
          )}

          {status && (
            <div className="status-grid">
              <StatusCard
                title="Backend"
                ok={status.backend.ok}
                rows={[["version", status.backend.version]]}
              />
              <StatusCard
                title="Ledger (SQLite)"
                ok={status.ledger.ok}
                rows={
                  status.ledger.ok
                    ? [
                        ["schema", `v${status.ledger.schema_version}`],
                        ...Object.entries(status.ledger.counts).map(
                          ([k, v]) => [k, String(v)] as [string, string],
                        ),
                      ]
                    : [["error", status.ledger.error]]
                }
              />
              <StatusCard
                title="Wiki"
                ok={status.wiki.ok}
                rows={
                  status.wiki.ok
                    ? Object.entries(status.wiki.page_counts).map(
                        ([k, v]) => [k, String(v)] as [string, string],
                      )
                    : [["error", status.wiki.error]]
                }
              />
              <StatusCard
                title="Scheduler"
                ok={status.scheduler.ok}
                rows={
                  status.scheduler.ok
                    ? [
                        ["running", status.scheduler.running ? "yes" : "no"],
                        ["jobs", String(status.scheduler.jobs.length)],
                      ]
                    : [["error", status.scheduler.error]]
                }
              />
              <StatusCard
                title="Ollama"
                ok={status.ollama.ok}
                rows={
                  status.ollama.ok
                    ? [
                        ["host", status.ollama.host],
                        ["model", status.ollama.configured_model],
                        [
                          "model present",
                          status.ollama.configured_model_present
                            ? "yes"
                            : "no",
                        ],
                        [
                          "available",
                          status.ollama.available_models.length
                            ? status.ollama.available_models.join(", ")
                            : "(none)",
                        ],
                      ]
                    : [
                        ["model", status.ollama.configured_model ?? "—"],
                        ["error", status.ollama.error],
                      ]
                }
              />
            </div>
          )}
        </div>
      </div>

      {status?.scheduler.ok && status.scheduler.running && (
        <div className="panel">
          <div className="panel-header">
            <span className="title">Background jobs</span>
            <span className="meta">
              keep running while the window is closed (tray icon stays alive)
            </span>
          </div>
          <div className="panel-body">
            <JobsTable
              jobs={status.scheduler.jobs}
              running={running}
              onRun={runJob}
            />
            <p className="dim" style={{ fontSize: 12, marginTop: 12 }}>
              Phase 1 ships stub jobs that just log they ran — useful for
              proving the scheduler fires. Real scrapers and signal math arrive
              in Phase 4.
            </p>
          </div>
        </div>
      )}
    </>
  );
}

function StatusCard({
  title,
  ok,
  rows,
}: {
  title: string;
  ok: boolean;
  rows: [string, string][];
}) {
  return (
    <div className={`status-card ${ok ? "ok" : "bad"}`}>
      <h3>
        <span className="dot" /> {title}
      </h3>
      {rows.map(([k, v]) => (
        <div key={k} className="row">
          <span className="k">{k}</span>
          <span className="v">{v}</span>
        </div>
      ))}
    </div>
  );
}

function JobsTable({
  jobs,
  running,
  onRun,
}: {
  jobs: SchedulerJob[];
  running: string | null;
  onRun: (id: string) => void;
}) {
  if (jobs.length === 0) return <p className="dim">No jobs registered.</p>;
  return (
    <table className="jobs-table">
      <thead>
        <tr>
          <th>Job</th>
          <th>Trigger</th>
          <th>Next run (UTC)</th>
          <th></th>
        </tr>
      </thead>
      <tbody>
        {jobs.map((j) => (
          <tr key={j.id}>
            <td>{j.name}</td>
            <td className="num dim">{j.trigger}</td>
            <td className="num">{formatNext(j.next_run)}</td>
            <td>
              <button onClick={() => onRun(j.id)} disabled={running === j.id}>
                {running === j.id ? "running…" : "run now"}
              </button>
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function formatNext(iso: string | null): string {
  if (!iso) return "—";
  try {
    const d = new Date(iso);
    return d.toISOString().replace("T", " ").slice(0, 19);
  } catch {
    return iso;
  }
}
