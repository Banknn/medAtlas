/**
 * The MedAtlas mark: a globe drawn with a meridian and an equator, the "atlas" of the name and a quiet
 * nod to an interface meant for any language. Decorative; the product name is always beside it.
 */
export function LogoMark({ size = 26 }: { size?: number }) {
  return (
    <svg
      aria-hidden="true"
      focusable="false"
      viewBox="0 0 24 24"
      width={size}
      height={size}
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinecap="round"
    >
      <circle cx="12" cy="12" r="9" />
      <ellipse cx="12" cy="12" rx="4" ry="9" />
      <path d="M3 12h18" />
    </svg>
  );
}
