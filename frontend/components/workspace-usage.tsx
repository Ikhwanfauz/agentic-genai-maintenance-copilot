import type { RunUsage } from "../lib/workspace-contract";

const accountingLabels = {
  complete: "Complete recorded usage",
  partial: "Partial usage. Counts include observed activity only.",
  unknown: "Usage is unknown. Available counts may be incomplete.",
  legacy: "Usage is unavailable for this legacy investigation.",
  no_calls: "No model calls were recorded for this investigation.",
};

const budgetLabels = {
  not_recorded: "No reservation recorded",
  reserved: "Reserved",
  in_progress: "In progress",
  unresolved: "Unresolved",
  settled: "Settled",
  not_sent: "Closed without a provider request",
};

function Usd({ amount }: { amount: string }) {
  const [whole, fraction] = amount.split(".");
  if (whole === "0" && fraction.startsWith("00") && /[1-9]/.test(fraction)) {
    return <><span aria-hidden="true">&lt;$0.01</span>
      <span className="sr-only">Less than one US cent. Exact amount {amount} US dollars.</span></>;
  }
  return <>${whole}.{fraction.replace(/0+$/, "").padEnd(2, "0")}</>;
}

export function WorkspaceUsage({ usage }: { usage: RunUsage | null | undefined }) {
  if (usage === undefined) return null;

  const details = usage && usage.accountingState !== "legacy" ? usage : null;
  const provider = details?.provider === "azure_openai" ? "Azure OpenAI"
    : details?.provider === "openai" ? "OpenAI"
    : details?.provider === "groq" ? "Groq" : null;
  return <section className="panel replay-panel" aria-labelledby="usage-title">
    <h2 id="usage-title">AI Usage &amp; Cost</h2>
    <p className="muted" role="status">{usage ? accountingLabels[usage.accountingState] : "Usage is temporarily unavailable."}</p>
    {details && <>
      <dl className="reading-box mt-3 grid grid-cols-2 gap-x-4 gap-y-3 break-words text-sm md:grid-cols-4">
        {(provider || details.model) && <div className="col-span-full min-w-0">
          <dt className="muted">Model identity</dt>
          <dd>{[provider, details.model].filter(Boolean).join(" · ")}</dd>
        </div>}
        <div><dt className="muted">Observed logical calls</dt><dd>{details.calls ?? "Unknown"}</dd></div>
        <div><dt className="muted">Observed input tokens</dt><dd>{details.inputTokens ?? "Unknown"}</dd></div>
        <div><dt className="muted">Observed output tokens</dt><dd>{details.outputTokens ?? "Unknown"}</dd></div>
        <div><dt className="muted">Observed total tokens</dt><dd>{details.totalTokens ?? "Unknown"}</dd></div>
        <div className="col-span-2"><dt className="muted">Estimated cost (USD)</dt>
          <dd>{details.costState === "estimated" && details.estimate !== null ? <Usd amount={details.estimate} />
            : details.costState === "unpriced" ? "Unpriced · no matching rate"
            : details.costState === "not_applicable" ? "Not applicable" : "Unknown"}</dd>
        </div>
        <div className="col-span-2"><dt className="muted">Budget reservation status</dt><dd>{budgetLabels[details.budget.state]}</dd></div>
        {details.budget.held !== null && <div className="col-span-2 min-w-0">
          <dt className="muted">Total held exposure (USD)</dt><dd><Usd amount={details.budget.held} /></dd>
        </div>}
        {details.budget.unresolved !== null && <div className="col-span-2 min-w-0">
          <dt className="muted">Unresolved portion of holds (USD)</dt><dd><Usd amount={details.budget.unresolved} /></dd>
        </div>}
      </dl>
      {details.budget.overage === true && <p className="mt-3" role="status">Recorded charge exceeded its reservation.</p>}
      {(details.costState === "estimated" || details.budget.held !== null || details.budget.unresolved !== null) &&
        <p className="muted mt-3 text-sm">Estimates may differ from provider bills. Holds represent potential charges.</p>}
    </>}
  </section>;
}
