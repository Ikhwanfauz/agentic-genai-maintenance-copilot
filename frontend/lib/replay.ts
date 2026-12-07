type Evidence = {
  category: string;
  title: string;
  citation: string;
  excerpt: string;
  provenance: "Fixture reference" | "Source excerpt" | "Illustrative note";
};

const observations = [
  {
    category: "Asset context",
    title: "Centrifugal pump P-101",
    citation: "asset:P-101",
    excerpt: "The scripted investigation resolves P-101 before evaluating its reported vibration.",
    provenance: "Fixture reference",
  },
  {
    category: "Maintenance history",
    title: "Routine vibration inspection",
    citation: "maintenance_record:3",
    excerpt: "Use the inspection record as maintenance context. A past inspection does not establish the cause of the current vibration.",
    provenance: "Illustrative note",
  },
  {
    category: "Sensor analysis",
    title: "Increasing vibration",
    citation: "sensor:P-101:vibration",
    excerpt: "The synthetic scenario describes an increasing vibration trend. A trend does not identify a failed part on its own.",
    provenance: "Illustrative note",
  },
] satisfies readonly Evidence[];

const guidance = [
  {
    category: "Engineering guidance",
    title: "Evaluate the trend",
    citation: "ENG-PUMP-001 | Elevated Vibration | pump_troubleshooting_guide.md",
    excerpt: "Evaluate vibration as a trend rather than relying on one reading.",
    provenance: "Source excerpt",
  },
  {
    category: "Engineering guidance",
    title: "Alignment inspection",
    citation: "ENG-MOTOR-001 | Alignment Inspection | motor_alignment_guide.md",
    excerpt: "The scripted diagnosis cites alignment guidance as support for a controlled inspection.",
    provenance: "Fixture reference",
  },
  {
    category: "Safety procedure",
    title: "Work-order approval",
    citation: "SOP-MAINT-001 | Work-Order Approval | maintenance_safety_procedure.md",
    excerpt: "Creating a proposed work order does not authorize physical maintenance.",
    provenance: "Source excerpt",
  },
] satisfies readonly Evidence[];

type Story = {
  id: string;
  sourceScenario: string;
  sourceVersion: number;
  title: string;
  label: string;
  question: string;
  evidence: readonly Evidence[];
  summary: string;
  uncertainty: string;
} & (
  | { outcome: "grounded"; confidence: "Medium"; proposal: { title: string; detail: string; priority: "High" } }
  | { outcome: "abstained"; confidence: "Low"; nextStep: string }
);

export const replayAsset = { code: "P-101", type: "Centrifugal pump" } as const;

export const stories = [
  {
    id: "grounded",
    sourceScenario: "v7.normal.p101-proposal-awaiting-approval",
    sourceVersion: 1,
    title: "Investigate rising pump vibration",
    label: "Grounded proposal",
    question: "Does the vibration evidence support a controlled inspection of P-101?",
    evidence: [...observations, ...guidance],
    outcome: "grounded",
    confidence: "Medium",
    summary: "P-101 has a mechanical vibration condition requiring controlled inspection.",
    uncertainty: "Coupling alignment is a possible contributor. The available evidence does not establish a failed bearing or a single root cause.",
    proposal: {
      title: "Inspect P-101 coupling alignment",
      detail: "A controlled alignment inspection can verify the developing vibration condition.",
      priority: "High",
    },
  },
  {
    id: "insufficient",
    sourceScenario: "v7.degraded.p101-empty-rag-results",
    sourceVersion: 1,
    title: "Assess vibration without engineering guidance",
    label: "Insufficient evidence",
    question: "Can the available P-101 evidence support a diagnosis without a relevant engineering reference?",
    evidence: [
      {
        ...observations[0],
        citation: "get_asset_details",
        excerpt: "The fixture requests asset details for P-101.",
      },
      {
        ...observations[1],
        title: "Maintenance context available",
        citation: "query_maintenance_history",
        excerpt: "The fixture requests recent maintenance history. This replay does not cite a specific record for the abstention.",
        provenance: "Fixture reference",
      },
      {
        ...observations[2],
        title: "Sensor evidence available",
        citation: "analyze_sensor_data",
        excerpt: "The fixture requests vibration and temperature analysis. It has no supporting engineering citation.",
        provenance: "Fixture reference",
      },
    ],
    outcome: "abstained",
    confidence: "Low",
    summary: "The available evidence is insufficient for a grounded P-101 diagnosis.",
    uncertainty: "The engineering-document search returned no relevant results for this case.",
    nextStep: "Obtain applicable engineering guidance and reassess the available evidence.",
  },
] as const satisfies readonly Story[];

export const replaySections = [
  { id: "case-overview", title: "Overview / Investigation" },
  { id: "case-evidence", title: "Evidence" },
  { id: "case-assessment", title: "Assessment and limits" },
  { id: "case-decision", title: "Proposed work and decision" },
] as const;
