import { initialsOf, type Rings } from "@/lib/story";

type Props = {
  state: Rings;
  /** Whose initials go in each ring. Without names the rings are just the mark. */
  family?: string | null;
  caregiver?: string | null;
  className?: string;
};

/** The two rings, drawn large: the family on the left, the caregiver on the
 *  right. The left one never moves. The right one leaves, looks, and links
 *  (DESIGN.md, "Two linked rings"). A picture only: the words beside it say
 *  the same thing, so it is hidden from a screen reader. */
export function Pair({ state, family = null, caregiver = null, className = "" }: Props) {
  const letters = "text-2xl font-semibold";
  return (
    <svg viewBox="16 0 212 104" aria-hidden="true" data-state={state} className={`pair ${className}`}>
      <circle cx="68" cy="52" r="44" fill="none" stroke="var(--ring)" strokeWidth="10" />
      {family ? (
        <text x="58" y="60" textAnchor="middle" fill="currentColor" className={`pair-family ${letters}`}>
          {initialsOf(family)}
        </text>
      ) : null}
      <g className="pair-b">
        <circle className="pair-solid" cx="132" cy="52" r="44" fill="none" stroke="var(--marigold)" strokeWidth="10" />
        <circle
          className="pair-dashed"
          cx="132"
          cy="52"
          r="44"
          fill="none"
          stroke={state === "failed" ? "var(--danger)" : "var(--marigold)"}
          strokeWidth="10"
          strokeDasharray="13.8 13.84"
        />
        {caregiver ? (
          <text x="142" y="60" textAnchor="middle" fill="currentColor" className={`pair-inside ${letters}`}>
            {initialsOf(caregiver)}
          </text>
        ) : null}
      </g>
      {/* Drawn last: here the family's ring passes over the caregiver's. */}
      <path d="M108.8 68.5A44 44 0 0 1 87.6 91.4" fill="none" stroke="var(--ring)" strokeWidth="10" />
    </svg>
  );
}
