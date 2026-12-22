/**
 * Impact view (chapter feature 3): shown on a machine's page while the model warns about it.
 * An ESTIMATE of what an unplanned stop of the machine would do to the rest of the line, from
 * a fork of the running simulation under stated assumptions. It sends nothing to the machine.
 */
import { useEffect, useState } from "react";

import { ApiError } from "../../api/rest.ts";
import type { ImpactEstimate } from "../../api/types.ts";
import { useModel, useRest } from "../context.ts";
import { activeWarning, assumptionText, headline, machineRows } from "../state/impact.ts";
import { useStore } from "../state/store.ts";
import { Tag } from "../ui/Tag.tsx";
import { StateBadge } from "./StateBadge.tsx";

function errorText(e: unknown): string {
  if (e instanceof ApiError) {
    const detail = typeof e.detail === "string" ? e.detail : JSON.stringify(e.detail);
    if (e.status === 409) return `Not available for this source: ${detail}`;
    return `Estimate failed (HTTP ${String(e.status)}): ${detail}`;
  }
  return `Estimate failed: ${String(e)}`;
}

export function ImpactCard({ machineId }: { machineId: string }) {
  const model = useModel();
  const rest = useRest();
  const alerts = useStore(model.alerts);
  const mode = useStore(model.modeStore);
  const warning = activeWarning(alerts.values(), machineId);
  const [asked, setAsked] = useState(0);
  const [res, setRes] = useState<{ req: string; est: ImpactEstimate | null; error: string | null } | null>(null);
  const key = warning?.alertId ?? null;
  const live = mode !== "replay";
  const req = key === null ? null : `${machineId}|${key}|${String(asked)}`;

  useEffect(() => {
    if (req === null || !live) return;
    let gone = false;
    rest
      .getImpact(machineId)
      .then((r) => {
        if (!gone) setRes({ req, est: r, error: null });
      })
      .catch((e: unknown) => {
        if (!gone) setRes({ req, est: null, error: errorText(e) });
      });
    return () => {
      gone = true;
    };
  }, [rest, machineId, req, live]);

  const current = res !== null && res.req === req ? res : null;
  const busy = live && req !== null && current === null;
  const est = current?.est ?? null;
  const error = current?.error ?? null;

  if (warning === null) return null;
  return (
    <section className="impact-card" data-testid="impact-card" aria-live="polite">
      <header className="card-head">
        <h3>If {machineId} stops</h3>
        <Tag tone="warn">estimate</Tag>
      </header>
      <p className="small impact-label" data-testid="impact-label">
        {est?.label ?? "Estimate from simulation assumptions. Not a forecast or a measurement."}
      </p>
      {!live && <p className="small muted">Not available in replay mode: the estimate forks the running simulation.</p>}
      {busy && <p className="small muted">Simulating the stop…</p>}
      {error !== null && (
        <p className="small error" data-testid="impact-error">
          {error}
        </p>
      )}
      {est !== null && !busy && (
        <>
          <p className="impact-headline" data-testid="impact-headline">
            {headline(est)}
          </p>
          {est.applied && (
            <ul className="impact-machines" data-testid="impact-machines">
              {machineRows(est).map((r) => (
                <li key={r.id}>
                  <span className="mono">{r.id}</span> <StateBadge state={r.effect as "STARVED" | "BLOCKED"} /> <span className="small">{r.text}</span>
                </li>
              ))}
              {est.machines.length === 0 && <li className="small muted">No other machine would be starved or blocked for long.</li>}
            </ul>
          )}
          <p className="micro muted" data-testid="impact-assumptions">
            {assumptionText(est)}
          </p>
        </>
      )}
      {live && (
        <button
          type="button"
          className="small"
          data-testid="impact-again"
          disabled={busy}
          onClick={() => {
            setAsked((n) => n + 1);
          }}
        >
          Estimate again
        </button>
      )}
    </section>
  );
}
