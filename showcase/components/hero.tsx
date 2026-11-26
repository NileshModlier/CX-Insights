"use client";

import { motion, useReducedMotion } from "framer-motion";
import { HoldoutChart } from "@/components/holdout-chart";

const cards = [
  {
    value: "1.07M",
    label: "Retail transactions",
    note: "Lines in the published Online Retail II extract. That workbook is not stored in this repository.",
  },
  {
    value: "Qualtrics",
    label: "Survey responses",
    note: "NPS, CSAT, five drivers, touchpoint, and a free-text comment. A response only sees invoices that have already happened.",
  },
  {
    value: "Star",
    label: "Schema EDW",
    note: "Customer, product, touchpoint, survey, theme, and date. Facts for sales, responses, themes, and churn scores.",
  },
  {
    value: "Incremental",
    label: "ETL",
    note: "SHA-256 on the raw file. A second load of the same bytes inserts nothing.",
  },
  {
    value: "In the build",
    label: "Data quality checks",
    note: "ERROR rules fail the build. Classified returns warn. The fixture build is 279 passes, 1 warning, 0 errors.",
  },
  {
    value: "7",
    label: "Comment themes",
    note: "Delivery, quality, value, support, website, returns, and other. Two prompts must agree.",
  },
  {
    value: "90 days",
    label: "Churn prediction model",
    note: "Recency rule, logistic regression, and gradient boosting. The test window starts after the training labels close.",
  },
  {
    value: "5",
    label: "Tableau dashboards",
    note: "NPS, CSAT, Drivers, Themes, and Churn Risk. Shared filters for country, touchpoint, time, theme, and segment.",
  },
];

const stack = ["PostgreSQL", "dbt Core", "Python", "Tableau", "scikit-learn", "OpenAI-compatible LLM"];

export function Hero() {
  const reduce = useReducedMotion();

  return (
    <section id="top" className="mx-auto max-w-6xl px-5 pt-16 pb-8">
      <div className="grid items-end gap-10 lg:grid-cols-[1.05fr_0.95fr]">
        <motion.div
          initial={reduce ? false : { opacity: 0, y: 16 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.6 }}
        >
          <p className="font-mono text-xs tracking-[0.22em] text-ember uppercase">Technical case study</p>
          <h1 className="mt-4 text-6xl font-semibold tracking-tight sm:text-7xl">CX Insights</h1>
          <p className="mt-4 max-w-xl text-2xl text-white/90">Customer Experience Intelligence Platform</p>
          <p className="mt-5 max-w-xl text-base leading-7 text-muted">
            Qualtrics responses joined to retail invoices, checked inside the warehouse build, scored for
            90-day churn, and read by five dashboards. Written for data engineering, analytics engineering,
            BI, customer experience, and machine learning teams.
          </p>
          <ul className="mt-6 flex flex-wrap gap-2">
            {stack.map((item) => (
              <li key={item} className="rounded-full border border-white/10 bg-white/4 px-3 py-1 text-xs text-white/80">
                {item}
              </li>
            ))}
          </ul>
        </motion.div>

        <motion.aside
          className="glass rounded-3xl p-5"
          initial={reduce ? false : { opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.7, delay: 0.1 }}
        >
          <div className="mb-4 flex items-start justify-between gap-4">
            <div>
              <p className="font-mono text-[11px] tracking-[0.18em] text-muted uppercase">Holdout ranking</p>
              <h2 className="mt-1 text-lg font-medium">Primary model: logistic regression</h2>
            </div>
            <p className="rounded-full bg-ember/15 px-3 py-1 font-mono text-xs text-ember">PR-AUC 0.834</p>
          </div>
          <div className="mb-4 grid grid-cols-3 gap-2">
            {[
              ["ROC-AUC", "0.810"],
              ["ECE", "0.067"],
              ["Top-decile lift", "2.33"],
            ].map(([label, value]) => (
              <div key={label} className="rounded-2xl border border-white/8 bg-black/20 px-3 py-3">
                <p className="text-[11px] text-muted">{label}</p>
                <p className="mt-1 font-mono text-lg text-white">{value}</p>
              </div>
            ))}
          </div>
          <HoldoutChart />
          <p className="mt-2 text-xs leading-5 text-muted">
            640 customers scored on 31 December 2010. The axis runs from 0 to 1. Logistic regression leads on
            PR-AUC. Gradient boosting has the lower calibration error, 0.057.
          </p>
        </motion.aside>
      </div>

      <div className="mt-10 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {cards.map((card, index) => (
          <motion.article
            key={card.label}
            className="glass rounded-2xl p-4"
            initial={reduce ? false : { opacity: 0, y: 12 }}
            whileInView={{ opacity: 1, y: 0 }}
            viewport={{ once: true, margin: "-40px" }}
            transition={{ duration: 0.4, delay: reduce ? 0 : index * 0.04 }}
          >
            <p className="font-mono text-2xl text-white">{card.value}</p>
            <h3 className="mt-2 text-sm font-medium">{card.label}</h3>
            <p className="mt-2 text-xs leading-5 text-muted">{card.note}</p>
          </motion.article>
        ))}
      </div>
    </section>
  );
}
