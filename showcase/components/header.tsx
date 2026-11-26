const links = [
  { href: "#problem", label: "Problem" },
  { href: "#architecture", label: "Architecture" },
  { href: "#evidence", label: "Evidence" },
];

export function Header() {
  return (
    <header className="sticky top-0 z-30 border-b border-white/10 bg-[#070910]/75 backdrop-blur-xl">
      <div className="mx-auto flex max-w-6xl items-center justify-between gap-3 px-4 py-4 sm:px-5">
        <a href="#top" className="flex items-center gap-3 text-sm font-medium tracking-wide">
          <span className="grid h-8 w-8 place-items-center rounded-lg bg-linear-to-br from-blue via-violet to-ember text-xs font-semibold text-[#070910]">
            CX
          </span>
          <span className="hidden min-[420px]:inline">CX Insights</span>
        </a>
        <nav className="flex items-center text-sm text-muted">
          {links.map((link) => (
            <a
              key={link.href}
              href={link.href}
              className="rounded-full px-2 py-1.5 transition hover:bg-white/6 hover:text-white sm:px-3"
            >
              {link.label}
            </a>
          ))}
        </nav>
      </div>
    </header>
  );
}
