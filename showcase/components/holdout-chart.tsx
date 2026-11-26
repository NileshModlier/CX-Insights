"use client";

import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

const data = [
  { model: "Recency", "PR-AUC": 0.833, "ROC-AUC": 0.811 },
  { model: "Logistic", "PR-AUC": 0.834, "ROC-AUC": 0.81 },
  { model: "Boosting", "PR-AUC": 0.819, "ROC-AUC": 0.801 },
];

export function HoldoutChart() {
  return (
    <div className="h-64 w-full">
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={data} barGap={6} barCategoryGap="28%">
          <CartesianGrid stroke="rgba(255,255,255,0.06)" vertical={false} />
          <XAxis dataKey="model" tick={{ fill: "#93a0b5", fontSize: 12 }} axisLine={false} tickLine={false} />
          <YAxis
            domain={[0, 1]}
            ticks={[0, 0.5, 1]}
            tick={{ fill: "#93a0b5", fontSize: 12 }}
            axisLine={false}
            tickLine={false}
            width={32}
          />
          <Tooltip
            cursor={{ fill: "rgba(255,255,255,0.04)" }}
            formatter={(value) => (typeof value === "number" ? value.toFixed(3) : String(value ?? ""))}
            contentStyle={{
              background: "#101422",
              border: "1px solid rgba(255,255,255,0.12)",
              borderRadius: 12,
              color: "#e8eef8",
            }}
          />
          <Legend wrapperStyle={{ fontSize: 12, color: "#93a0b5" }} />
          <Bar dataKey="PR-AUC" fill="#ff8a3d" radius={[5, 5, 0, 0]} />
          <Bar dataKey="ROC-AUC" fill="#6aa4ff" radius={[5, 5, 0, 0]} />
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}
