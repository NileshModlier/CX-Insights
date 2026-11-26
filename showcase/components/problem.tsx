"use client";

import { motion, useReducedMotion } from "framer-motion";

const before = [
  "Disconnected surveys",
  "Customer feedback silos",
  "No link to revenue",
  "Unknown churn risk",
  "Manual comment analysis",
  "Slow decision making",
];

const after = [
  "CX Insights",
  "Unified customer intelligence",
  "Predictive analytics",
  "Comment intelligence",
];

export function Problem() {
  const reduce = useReducedMotion();

  return (
    <section id="problem" className="section-anchor mx-auto max-w-6xl px-5 py-20">
      <div className="max-w-2xl">
        <p className="font-mono text-xs tracking-[0.22em] text-blue uppercase">01 — Business problem</p>
        <h2 className="mt-3 text-4xl font-semibold tracking-tight">Feedback that never meets the invoice</h2>
        <p className="mt-4 text-muted leading-7">
          A satisfaction export and a retail ledger answer different questions until they share a customer and a
          clock. CX Insights puts both on that clock, then asks two further questions: what the comment is about,
          and who is likely to go quiet for the next 90 days.
        </p>
      </div>

      <div className="mt-12 grid gap-6 lg:grid-cols-[1fr_auto_1fr] lg:items-start">
        <ol className="space-y-3">
          {before.map((step, index) => (
            <motion.li
              key={step}
              className="glass flex items-center gap-4 rounded-2xl px-4 py-4"
              initial={reduce ? false : { opacity: 0, x: -12 }}
              whileInView={{ opacity: 1, x: 0 }}
              viewport={{ once: true }}
              transition={{ delay: reduce ? 0 : index * 0.05 }}
            >
              <span className="font-mono text-xs text-ember">{String(index + 1).padStart(2, "0")}</span>
              <span>{step}</span>
            </motion.li>
          ))}
        </ol>

        <div className="flex items-center justify-center lg:pt-24">
          <div className="rounded-full border border-ember/40 bg-ember/15 px-5 py-3 font-mono text-xs tracking-[0.2em] text-ember uppercase">
            Then
          </div>
        </div>

        <ol className="space-y-3 lg:pt-16">
          {after.map((step, index) => (
            <motion.li
              key={step}
              className="glass flex items-center gap-4 rounded-2xl border-violet/30 px-4 py-4"
              initial={reduce ? false : { opacity: 0, x: 12 }}
              whileInView={{ opacity: 1, x: 0 }}
              viewport={{ once: true }}
              transition={{ delay: reduce ? 0 : 0.2 + index * 0.06 }}
            >
              <span className="h-2 w-2 rounded-full bg-linear-to-r from-blue to-violet" />
              <span className={index === 0 ? "text-lg font-medium" : ""}>{step}</span>
            </motion.li>
          ))}
        </ol>
      </div>
    </section>
  );
}
