import type { HistoryRun } from "./workspace-contract";

export const runLabels = {
  running: "Running", waiting_for_approval: "Awaiting decision", completed: "Completed",
  failed: "Failed", abstained: "Abstained", unknown: "Status unavailable",
} as const;

const utcFormat = new Intl.DateTimeFormat("en-GB", {
  dateStyle: "medium", timeStyle: "short", timeZone: "UTC",
});

export function formatRunTime(value: string) {
  return `${utcFormat.format(new Date(value))} UTC`;
}

export function historyLinkName(run: HistoryRun) {
  return `Investigation started ${formatRunTime(run.started)}, ${runLabels[run.status]}, run reference ${run.id}`;
}
