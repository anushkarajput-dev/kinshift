/** The mark: two linked rings. The green one is a family, the marigold one is
 *  the caregiver who comes to them, and a shift is the link (DESIGN.md). The
 *  short arc drawn last is what makes them linked and not just overlapping. */
export function Logo({ size = 28 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 64 64" aria-hidden="true">
      <rect width="64" height="64" rx="15" fill="var(--deep)" />
      <g fill="none" strokeWidth="6">
        <circle cx="25" cy="32" r="11.5" stroke="var(--ring-bright)" />
        <circle cx="39" cy="32" r="11.5" stroke="var(--marigold)" />
        <path d="M36.5 32a11.5 11.5 0 0 1-9.5 11.33" stroke="var(--ring-bright)" />
      </g>
    </svg>
  );
}

export function Wordmark() {
  return (
    <span className="flex items-center gap-2 text-lg font-semibold tracking-tight">
      <Logo />
      Kinshift
    </span>
  );
}
