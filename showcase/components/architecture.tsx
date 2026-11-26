"use client";

import { motion, useReducedMotion } from "framer-motion";
import { useState } from "react";
import { BrainCircuit, Database, GitMerge, LayoutDashboard, MessagesSquare, ShieldCheck, Workflow } from "lucide-react";

type Stage = {
  id: string;
  title: string;
  kicker: string;
  summary: string;
  points: string[];
};

const spine: Stage[] = [
  {
    id: "qualtrics",
    title: "Qualtrics exports",
    kicker: "Source",
    summary: "The survey file keeps the three Qualtrics header rows and integer recodes. NPS is 0–10. CSAT and the five drivers are 1–5.",
    points: [
      "Touchpoint and a free-text comment sit on the same response as the scores.",
      "The generator will not open a survey before the focal invoice.",
      "Online Retail II supplies the transaction columns. Online Retail I is rejected.",
    ],
  },
  {
    id: "ingestion",
    title: "Ingestion layer",
    kicker: "Landing",
    summary: "A Python loader, SQLAlchemy on PostgreSQL, lands each source file before dbt runs.",
    points: [
      "Transactions, survey, manifest, classifications, and churn scores each have a landing table.",
      "ops.load_log records the file name, checksum, rows read, rows inserted, and watermark.",
      "Guest checkout lines stay in the sales fact with a null customer key.",
    ],
  },
  {
    id: "etl",
    title: "Incremental ETL",
    kicker: "Loads",
    summary: "The same file does not get to enter twice. Facts insert only rows from a new load id.",
    points: [
      "Identity is the SHA-256 of the raw bytes.",
      "A repeated file is marked skipped_duplicate and inserts 0 rows.",
      "The watermark is the latest business timestamp on a successful file.",
    ],
  },
  {
    id: "dbt",
    title: "dbt transformations",
    kicker: "Models",
    summary: "dbt Core builds raw views, staging, a customer snapshot, core facts, marts, and the data-quality schema.",
    points: [
      "dim_customer is slowly changing on country. Facts store the version current at the event.",
      "Cancellations are invoices that start with C, or lines with a negative quantity.",
      "Data-quality tests run in the same build as the models.",
    ],
  },
  {
    id: "edw",
    title: "PostgreSQL EDW",
    kicker: "Warehouse",
    summary: "The star schema is the system of record for the dashboards. Dashboard math is not computed from raw files.",
    points: [
      "Dimensions: customer, product, touchpoint, survey, theme, date.",
      "Facts: survey response, sales line, comment theme, churn score.",
      "The local database listens on port 5435 so it can sit beside other Postgres instances.",
    ],
  },
  {
    id: "intelligence",
    title: "Customer intelligence layer",
    kicker: "Marts",
    summary: "Two marts feed every dashboard. Filters are country, touchpoint, time, theme, and customer segment.",
    points: [
      "mart_bi_survey is one row per response. Segment comes from the NPS band.",
      "mart_bi_churn is one row per customer, score date, and model.",
      "A survey after the score date does not attach. That customer stays Unscored.",
    ],
  },
];

const branches: Stage[] = [
  {
    id: "tableau",
    title: "Tableau analytics",
    kicker: "Dashboards",
    summary: "Five dashboards read the same marts: NPS Overview, CSAT Analysis, Drivers, Themes, and Churn Risk.",
    points: [
      "The workbook is tableau/CX Insights.twb.",
      "Tableau Desktop was not installed in the environment that wrote the file.",
      "python -m bi serves the same five views and the same five filters in a browser.",
    ],
  },
  {
    id: "ml",
    title: "ML models",
    kicker: "Churn",
    summary: "Three models score the chance of no positive purchase in the next 90 days. Features stop at the score timestamp.",
    points: [
      "Features: recency, frequency, monetary value, cancellation rate, latest NPS, latest CSAT, detractor flag, negative themes.",
      "Train as of 30 June 2010. Test as of 31 December 2010, after the training labels have closed.",
      "Logistic regression is primary because its test PR-AUC is 0.834.",
    ],
  },
  {
    id: "llm",
    title: "LLM theme analysis",
    kicker: "Comments",
    summary: "An OpenAI-compatible client classifies each non-blank comment at temperature 0 against a strict JSON schema.",
    points: [
      "Two prompts must name the same theme. Confidence is the lower of the two scores.",
      "Disagreement, invalid JSON, or confidence under 0.6 goes to a review queue.",
      "A live model accuracy is not published. The 150-comment gold set scores at macro F1 1 against itself.",
    ],
  },
];

const icons: Record<string, typeof Database> = {
  qualtrics: MessagesSquare,
  ingestion: Workflow,
  etl: GitMerge,
  dbt: ShieldCheck,
  edw: Database,
  intelligence: BrainCircuit,
  tableau: LayoutDashboard,
  ml: BrainCircuit,
  llm: MessagesSquare,
};

export function Architecture() {
  const [active, setActive] = useState("intelligence");
  const reduce = useReducedMotion();
  const selected = [...spine, ...branches].find((stage) => stage.id === active) ?? spine[0];
  const Icon = icons[selected.id];

  return (
    <section id="architecture" className="section-anchor mx-auto max-w-6xl px-5 py-20">
      <div className="max-w-2xl">
        <p className="font-mono text-xs tracking-[0.22em] text-violet uppercase">02 — Architecture</p>
        <h2 className="mt-3 text-4xl font-semibold tracking-tight">From an export to a score</h2>
        <p className="mt-4 leading-7 text-muted">
          Select a stage. The panel on the right is the contract for that stage, not a slogan.
        </p>
      </div>

      <div className="mt-12 grid gap-8 lg:grid-cols-[minmax(0,1fr)_360px]">
        <div>
          <div className="relative pl-8">
            <div className="absolute top-2 bottom-2 left-[7px] w-px bg-linear-to-b from-blue via-violet to-ember" />
            {[0, 1.6, 3.2].map((delay) => (
              <motion.span
                key={delay}
                className="absolute left-[2px] h-2.5 w-2.5 rounded-full bg-ember shadow-[0_0_16px_#ff8a3d]"
                initial={false}
                animate={reduce ? { top: "46%", opacity: 0.85 } : { top: ["0%", "100%"], opacity: [0, 1, 1, 0] }}
                transition={reduce ? { duration: 0 } : { duration: 4.8, repeat: Infinity, ease: "linear", delay }}
              />
            ))}
            <ol className="space-y-3">
              {spine.map((stage) => (
                <li key={stage.id}>
                  <StageButton stage={stage} active={active === stage.id} onSelect={setActive} />
                </li>
              ))}
            </ol>
          </div>

          <div className="mt-4 grid gap-3 sm:grid-cols-3">
            {branches.map((stage) => (
              <StageButton key={stage.id} stage={stage} active={active === stage.id} onSelect={setActive} compact />
            ))}
          </div>
        </div>

        <aside className="glass h-fit rounded-3xl p-6 lg:sticky lg:top-24">
          <Icon className="text-ember" size={22} />
          <p className="mt-4 font-mono text-[11px] tracking-[0.18em] text-muted uppercase">{selected.kicker}</p>
          <h3 className="mt-2 text-2xl font-medium">{selected.title}</h3>
          <p className="mt-3 text-sm leading-6 text-muted">{selected.summary}</p>
          <ul className="mt-5 space-y-3 text-sm leading-6">
            {selected.points.map((point) => (
              <li key={point} className="border-t border-white/8 pt-3">
                {point}
              </li>
            ))}
          </ul>
        </aside>
      </div>
    </section>
  );
}

function StageButton({
  stage,
  active,
  onSelect,
  compact = false,
}: {
  stage: Stage;
  active: boolean;
  onSelect: (id: string) => void;
  compact?: boolean;
}) {
  return (
    <button
      type="button"
      aria-pressed={active}
      onClick={() => onSelect(stage.id)}
      className={`w-full rounded-2xl border text-left transition ${compact ? "px-3 py-3" : "px-4 py-3"} ${
        active
          ? "border-ember/50 bg-ember/10"
          : "border-white/10 bg-white/3 hover:border-white/25"
      }`}
    >
      <span className="block font-mono text-[10px] tracking-[0.16em] text-muted uppercase">{stage.kicker}</span>
      <span className="mt-1 block text-sm font-medium">{stage.title}</span>
    </button>
  );
}
