export function Footer() {
  return (
    <footer className="border-t border-white/10">
      <div className="mx-auto flex max-w-6xl flex-col gap-3 px-5 py-8 text-sm text-muted sm:flex-row sm:items-end sm:justify-between">
        <div>
          <p className="text-white">CX Insights</p>
          <p className="mt-1 max-w-xl leading-6">
            A technical case study, not a product. Transaction columns follow Online Retail II, Chen 2012, UCI
            dataset 502, DOI 10.24432/C5CG6D, CC BY 4.0. The workbook is not redistributed.
          </p>
        </div>
        <p className="font-mono text-xs">python -m bi · port 8765</p>
      </div>
    </footer>
  );
}
