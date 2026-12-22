// @vitest-environment jsdom
/**
 * Chapter feature 3: the impact view. Pure helpers, and the card on a machine's page: hidden
 * without a model warning, shown (and labelled as an estimate) while one is active, the 409
 * message for a source that cannot fork, and no request in replay mode.
 */
import { cleanup, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import type { ImpactEstimate } from "../api/types.ts";
import { OPERATOR, alert, pathOf, renderDashboard, type Route } from "../test/dashboard.tsx";
import { activeWarning, assumptionText, headline, machineRows, minutes } from "./state/impact.ts";

afterEach(() => {
  cleanup();
});

function estimate(over: Partial<ImpactEstimate> = {}): ImpactEstimate {
  return {
    machineId: "CNC-01",
    asOf: "2026-01-01T00:01:00Z",
    applied: true,
    outageS: 960,
    horizonS: 1260,
    repairDelayS: [120, 600],
    repairS: 600,
    assumptions: "config/chapter/impact.yaml",
    outputAtRisk: 42,
    baselineProduced: 190,
    scenarioProduced: 148,
    machines: [
      { machineId: "CNV-01", effect: "BLOCKED", extraStarvedS: 0, extraBlockedS: 300, firstS: 75 },
      { machineId: "INSP-01", effect: "STARVED", extraStarvedS: 900, extraBlockedS: 0, firstS: 20 },
    ],
    label: "Estimate from simulation assumptions: an unplanned stop. Not a forecast or a measurement.",
    elapsedMs: 300,
    ...over,
  };
}

const warning = alert({ alertId: "w1", machineId: "CNC-01", kind: "predicted_warning", severity: "WARNING", source: "inference" });

const impactRoute =
  (res: { status?: number; body: unknown }): Route =>
  (c) =>
    pathOf(c) === "/impact" ? res : undefined;

describe("impact helpers", () => {
  it("finds the newest active inference warning of a machine", () => {
    const old = { ...warning, alertId: "w0", ts: "2026-01-01T00:00:01Z" };
    const engineFault = alert({ alertId: "f1", machineId: "CNC-01" });
    const closed = { ...warning, alertId: "w2", ts: "2026-01-01T00:09:00Z", active: false };
    expect(activeWarning([old, warning, engineFault, closed], "CNC-01")?.alertId).toBe("w1");
    expect(activeWarning([engineFault], "CNC-01")).toBeNull();
    expect(activeWarning([warning], "INSP-01")).toBeNull();
  });

  it("orders machines by extra time and words the headline and assumptions", () => {
    const est = estimate();
    expect(machineRows(est).map((r) => r.id)).toEqual(["INSP-01", "CNV-01"]);
    expect(machineRows(est)[0]?.text).toBe("starved for about 15 min more, from about 20 s after the stop");
    expect(headline(est)).toBe("About 42 parts of line output at risk within 21 min.");
    expect(assumptionText(est)).toContain("16 min");
    expect(assumptionText(est)).toContain("config/chapter/impact.yaml");
    expect(minutes(45)).toBe("45 s");
    expect(minutes(150)).toBe("2.5 min");
  });

  it("gives no number when the simulation could not stop the machine", () => {
    expect(headline(estimate({ applied: false, note: "maintenance already in progress", outputAtRisk: null }))).toBe(
      "No estimate: maintenance already in progress.",
    );
  });
});

describe("impact card", () => {
  it("is hidden without a model warning", async () => {
    const h = renderDashboard({ route: "/machines/CNC-01", auth: OPERATOR, routes: [impactRoute({ body: estimate() })] });
    await screen.findByTestId("page-machine");
    expect(screen.queryByTestId("impact-card")).toBeNull();
    expect(h.calls.some((c) => pathOf(c) === "/impact")).toBe(false);
  });

  it("shows the estimate, labelled, while a warning is active", async () => {
    const h = renderDashboard({ route: "/machines/CNC-01", auth: OPERATOR, alerts: [warning], routes: [impactRoute({ body: estimate() })] });
    expect(await screen.findByTestId("impact-card")).toBeTruthy();
    await waitFor(() => {
      expect(screen.getByTestId("impact-headline").textContent).toBe("About 42 parts of line output at risk within 21 min.");
    });
    expect(screen.getByTestId("impact-label").textContent).toContain("Estimate from simulation assumptions");
    expect(screen.getByTestId("impact-machines").textContent).toContain("INSP-01");
    expect(screen.getByTestId("impact-assumptions").textContent).toContain("config/chapter/impact.yaml");
    const call = h.calls.find((c) => pathOf(c) === "/impact");
    expect(call === undefined ? null : new URL(call.url).searchParams.get("machineId")).toBe("CNC-01");
  });

  it("says when the source cannot fork a simulation", async () => {
    renderDashboard({
      route: "/machines/CNC-01",
      auth: OPERATOR,
      alerts: [warning],
      routes: [impactRoute({ status: 409, body: { detail: "the active source (file adapter) does not support what-if" } })],
    });
    await waitFor(() => {
      expect(screen.getByTestId("impact-error").textContent).toContain("Not available for this source");
    });
  });
});
