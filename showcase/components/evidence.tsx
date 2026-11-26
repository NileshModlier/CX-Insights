import { HoldoutChart } from "@/components/holdout-chart";

const checks = [
  ["Responses in the fixture", "4"],
  ["NPS, all responses", "−25"],
  ["NPS, Passive only", "0"],
  ["Mean CSAT", "3.75"],
  ["dbt build", "279 pass · 1 warn · 0 error"],
  ["Second load inserted", "0 rows"],
  ["Gold comments", "150"],
  ["Gold set against itself", "macro F1 1"],
];

export function Evidence() {
  return (
    <section id="evidence" className="section-anchor mx-auto max-w-6xl px-5 py-20">
      <div className="max-w-2xl">
        <p className="font-mono text-xs tracking-[0.22em] text-ember uppercase">03 — Evidence</p>
        <h2 className="mt-3 text-4xl font-semibold tracking-tight">Numbers a reviewer can check</h2>
        <p className="mt-4 leading-7 text-muted">
          The published Online Retail II extract has 1,067,371 lines. This repository does not contain that file.
          The figures below are from the reproducible fixture, the 640-customer holdout, and the theme harness.
        </p>
      </div>

      <div className="mt-10 grid gap-4 lg:grid-cols-[0.9fr_1.1fr]">
        <div className="glass rounded-3xl p-6">
          <h3 className="text-lg font-medium">What the fixture shows</h3>
          <dl className="mt-5 divide-y divide-white/8">
            {checks.map(([label, value]) => (
              <div key={label} className="flex items-baseline justify-between gap-4 py-3">
                <dt className="text-sm text-muted">{label}</dt>
                <dd className="font-mono text-sm text-white">{value}</dd>
              </div>
            ))}
          </dl>
        </div>

        <div className="glass rounded-3xl p-6">
          <h3 className="text-lg font-medium">Holdout, full scale</h3>
          <p className="mt-2 text-sm text-muted">Train churn rate 0.308. Test churn rate 0.430. Lift is 2.33 for all three models because the top 64 scores are all churned.</p>
          <div className="mt-4">
            <HoldoutChart />
          </div>
        </div>
      </div>

      <article className="glass mt-4 rounded-3xl p-6">
        <p className="font-mono text-[11px] tracking-[0.18em] text-blue uppercase">As-of cutoff · customer 90001</p>
        <h3 className="mt-2 text-2xl font-medium">The June survey is not a feature of the June score</h3>
        <div className="mt-5 grid gap-3 font-mono text-sm sm:grid-cols-2 lg:grid-cols-4">
          {[
            ["Score date", "2010-06-01 23:59"],
            ["Monetary value", "133.80"],
            ["Latest NPS", "null"],
            ["Left out", "13 Jun survey, 15 Jul return"],
          ].map(([label, value]) => (
            <div key={label} className="rounded-2xl border border-white/8 bg-black/25 px-4 py-4">
              <p className="text-[11px] text-muted">{label}</p>
              <p className="mt-2 text-white">{value}</p>
            </div>
          ))}
        </div>
        <p className="mt-5 max-w-3xl text-sm leading-6 text-muted">
          Logistic regression scores this customer at 0.180 and the French detractor at 0.137. Gradient boosting
          reverses that order, 0.099 against 0.296. Both scores are stored. A live language-model accuracy is not
          stored, so this page does not quote one.
        </p>
      </article>
    </section>
  );
}
