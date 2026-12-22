/**
 * Impact view (chapter feature 3): pure helpers, unit tested.
 *
 * When the model warns about a machine, the dashboard asks the backend for an ESTIMATE of what an
 * unplanned stop of that machine would do to the rest of the line (`GET /impact`). The backend
 * forks the running simulation; the outage length comes from the chapter's stated assumptions.
 * Everything shown is labelled as an estimate from simulation assumptions.
 */
import type { Alert, ImpactEstimate, ImpactMachine } from "../../api/types.ts";

/** Alert kinds raised by live inference that open the impact view (engine.yaml, ADR 0030). */
export const WARNING_KINDS: readonly string[] = ["predicted_warning", "predicted_fault", "unusual_behaviour"];

/** The newest active inference warning about `machineId`, or null. */
export function activeWarning(alerts: Iterable<Alert>, machineId: string): Alert | null {
  let best: Alert | null = null;
  for (const a of alerts) {
    if (a.machineId !== machineId || !a.active || !WARNING_KINDS.includes(a.kind)) continue;
    if (best === null || a.ts > best.ts) best = a;
  }
  return best;
}

export function minutes(s: number): string {
  if (s < 90) return `${String(Math.round(s))} s`;
  return `${(s / 60).toFixed(s < 600 ? 1 : 0)} min`;
}

/** One line per affected machine, worst first (most extra time). */
export function machineRows(est: ImpactEstimate): { id: string; effect: string; text: string }[] {
  const extra = (m: ImpactMachine): number => (m.effect === "STARVED" ? m.extraStarvedS : m.extraBlockedS);
  return [...est.machines]
    .sort((a, b) => extra(b) - extra(a))
    .map((m) => {
      const when = m.firstS === null || m.firstS === undefined ? "" : `, from about ${minutes(m.firstS)} after the stop`;
      return { id: m.machineId, effect: m.effect, text: `${m.effect.toLowerCase()} for about ${minutes(extra(m))} more${when}` };
    });
}

/** The headline: parts at risk within the simulated window, or why there is no number. */
export function headline(est: ImpactEstimate): string {
  if (!est.applied) return `No estimate: ${est.note ?? "the simulation could not take the machine out of service"}.`;
  const n = est.outputAtRisk ?? null;
  if (n === null) return "No output estimate from this source.";
  const parts = `${String(n)} part${n === 1 ? "" : "s"}`;
  return `About ${parts} of line output at risk within ${minutes(est.horizonS)}.`;
}

/** The assumptions in one sentence (always shown next to the numbers). */
export function assumptionText(est: ImpactEstimate): string {
  const [lo, hi] = est.repairDelayS;
  return `Assumed unplanned stop of ${minutes(est.outageS)}: repair delay ${minutes(lo ?? 0)} to ${minutes(hi ?? 0)} (mean used) plus ${minutes(est.repairS)} repair, from ${est.assumptions}.`;
}
