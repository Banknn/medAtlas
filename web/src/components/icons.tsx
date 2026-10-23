import type { SVGProps } from "react";

/**
 * A small icon set, drawn here so the app needs no icon dependency. Every icon is decorative: it sits
 * beside a text label and is hidden from assistive technology. They share one grid (20 by 20) and one
 * stroke, and use `currentColor`, so they follow the text colour in light and dark.
 */
function Icon({ children, ...props }: SVGProps<SVGSVGElement>) {
  return (
    <svg
      aria-hidden="true"
      focusable="false"
      viewBox="0 0 20 20"
      width="20"
      height="20"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.6"
      strokeLinecap="round"
      strokeLinejoin="round"
      {...props}
    >
      {children}
    </svg>
  );
}

export const DocumentIcon = (props: SVGProps<SVGSVGElement>) => (
  <Icon {...props}>
    <path d="M5.5 2.75h6l3.5 3.5v10a1 1 0 0 1-1 1h-8.5a1 1 0 0 1-1-1v-12.5a1 1 0 0 1 1-1Z" />
    <path d="M11.5 2.75v3.5h3.5M7.5 10.5h5M7.5 13.5h5" />
  </Icon>
);

export const PeopleIcon = (props: SVGProps<SVGSVGElement>) => (
  <Icon {...props}>
    <circle cx="8" cy="7" r="2.75" />
    <path d="M2.75 16.25c.4-2.6 2.5-4 5.25-4s4.85 1.4 5.25 4" />
    <path d="M13 4.6a2.75 2.75 0 0 1 0 4.8M14.5 12.4c1.6.4 2.55 1.6 2.75 3.4" />
  </Icon>
);

export const PulseIcon = (props: SVGProps<SVGSVGElement>) => (
  <Icon {...props}>
    <path d="M2.5 10.5h3l2-5.5 3.5 10 2-4.5h4.5" />
  </Icon>
);

export const UploadIcon = (props: SVGProps<SVGSVGElement>) => (
  <Icon {...props}>
    <path d="M10 13V3.75M6.5 7 10 3.5 13.5 7M3.5 13.5v2a1 1 0 0 0 1 1h11a1 1 0 0 0 1-1v-2" />
  </Icon>
);

export const DownloadIcon = (props: SVGProps<SVGSVGElement>) => (
  <Icon {...props}>
    <path d="M10 3.5v9.25M6.5 9.5 10 13l3.5-3.5M3.5 13.5v2a1 1 0 0 0 1 1h11a1 1 0 0 0 1-1v-2" />
  </Icon>
);

export const ReadIcon = (props: SVGProps<SVGSVGElement>) => (
  <Icon {...props}>
    <path d="M10 5.25C8.75 4.25 6.75 3.75 3.5 3.75v11c3.25 0 5.25.5 6.5 1.5 1.25-1 3.25-1.5 6.5-1.5v-11c-3.25 0-5.25.5-6.5 1.5ZM10 5.25v11" />
  </Icon>
);

export const PlusIcon = (props: SVGProps<SVGSVGElement>) => (
  <Icon {...props}>
    <path d="M10 4.25v11.5M4.25 10h11.5" />
  </Icon>
);

export const MenuIcon = (props: SVGProps<SVGSVGElement>) => (
  <Icon {...props}>
    <path d="M3.5 5.75h13M3.5 10h13M3.5 14.25h13" />
  </Icon>
);

export const CloseIcon = (props: SVGProps<SVGSVGElement>) => (
  <Icon {...props}>
    <path d="m5 5 10 10M15 5 5 15" />
  </Icon>
);

export const ChevronIcon = (props: SVGProps<SVGSVGElement>) => (
  <Icon {...props}>
    <path d="m7.5 4.5 5.5 5.5-5.5 5.5" />
  </Icon>
);

export const CheckIcon = (props: SVGProps<SVGSVGElement>) => (
  <Icon {...props}>
    <path d="m4.5 10.5 3.5 3.5 7.5-8.5" />
  </Icon>
);

export const InfoIcon = (props: SVGProps<SVGSVGElement>) => (
  <Icon {...props}>
    <circle cx="10" cy="10" r="7.25" />
    <path d="M10 9v4.5M10 6.5v.01" />
  </Icon>
);

export const AlertIcon = (props: SVGProps<SVGSVGElement>) => (
  <Icon {...props}>
    <path d="M10 3.25 17.25 16H2.75L10 3.25Z" />
    <path d="M10 8.25v3.5M10 13.75v.01" />
  </Icon>
);

export const SparkIcon = (props: SVGProps<SVGSVGElement>) => (
  <Icon {...props}>
    <path d="M10 2.75 11.9 8.1 17.25 10l-5.35 1.9L10 17.25 8.1 11.9 2.75 10l5.35-1.9L10 2.75Z" />
  </Icon>
);

export const DashedCircleIcon = (props: SVGProps<SVGSVGElement>) => (
  <Icon {...props} strokeDasharray="2.4 2.6">
    <circle cx="10" cy="10" r="7.25" />
  </Icon>
);

export const QuoteIcon = (props: SVGProps<SVGSVGElement>) => (
  <Icon {...props}>
    <path d="M4.5 13.5v-3.25a3.5 3.5 0 0 1 3.5-3.5M11 13.5v-3.25a3.5 3.5 0 0 1 3.5-3.5" />
    <path d="M4.5 13.5h3v-3h-3zM11 13.5h3v-3h-3z" />
  </Icon>
);

export const PencilIcon = (props: SVGProps<SVGSVGElement>) => (
  <Icon {...props}>
    <path d="m12.5 4.5 3 3M4 16l.75-3.25L13 4.5l2.5 2.5-8.25 8.25L4 16Z" />
  </Icon>
);

export const CrossIcon = (props: SVGProps<SVGSVGElement>) => (
  <Icon {...props}>
    <circle cx="10" cy="10" r="6.75" />
    <path d="m7.5 7.5 5 5m0-5-5 5" />
  </Icon>
);

export const ReviewIcon = (props: SVGProps<SVGSVGElement>) => (
  <Icon {...props}>
    <path d="M6 3.25h8a1 1 0 0 1 1 1v12.5l-5-2.5-5 2.5V4.25a1 1 0 0 1 1-1Z" />
    <path d="m7.5 8.25 1.75 1.75 3.25-3.5" />
  </Icon>
);

/** Points to what comes next in reading order; the shell mirrors it for right-to-left text. */
export const ArrowIcon = (props: SVGProps<SVGSVGElement>) => (
  <Icon {...props}>
    <path d="M4 10h11.5m-4-4 4 4-4 4" />
  </Icon>
);

export const BookIcon = (props: SVGProps<SVGSVGElement>) => (
  <Icon {...props}>
    <path d="M4.5 3.75h8.5a1.5 1.5 0 0 1 1.5 1.5v10.5h-8.5a1.5 1.5 0 0 0-1.5 1.5V3.75Z" />
    <path d="M4.5 15.75a1.5 1.5 0 0 1 1.5-1.5h8.5M7.5 7.25h4.5M7.5 10h3" />
  </Icon>
);

export const SearchIcon = (props: SVGProps<SVGSVGElement>) => (
  <Icon {...props}>
    <circle cx="8.75" cy="8.75" r="5" />
    <path d="m12.5 12.5 4.25 4.25" />
  </Icon>
);

export const LayersIcon = (props: SVGProps<SVGSVGElement>) => (
  <Icon {...props}>
    <path d="M10 2.75 17 6.25 10 9.75 3 6.25 10 2.75Z" />
    <path d="m3 10 7 3.5 7-3.5M3 13.75 10 17.25l7-3.5" />
  </Icon>
);

export const ShieldIcon = (props: SVGProps<SVGSVGElement>) => (
  <Icon {...props}>
    <path d="M10 2.75 15.5 4.5v4.75c0 3.4-2.2 6.2-5.5 8-3.3-1.8-5.5-4.6-5.5-8V4.5L10 2.75Z" />
    <path d="m7.5 9.75 1.75 1.75 3.25-3.5" />
  </Icon>
);
