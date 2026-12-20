import { useId } from "react";
// Fixed coordinates keep the tree silhouettes identical during hydration.
function Pines({ prefix, right = false }: { prefix: string; right?: boolean }) {
  return (
    <g transform={right ? "translate(1440 0) scale(-1 1)" : undefined}>
      {Array.from({ length: 60 }, (_, i) => {
        const x = i * 8;
        const height = (1 - i / 61) * (50 + ((i * 173) % 95));
        return (
          <use
            key={i}
            href={"#" + prefix + "pine"}
            transform={`translate(${x} ${434 + x * 0.26 + 14 * Math.sin(i / 6)}) scale(${height / 100})`}
          />
        );
      })}
      <path d="M0 410 Q120 450 202 462 T430 528 L530 565 H0Z" />
      <use
        href={"#" + prefix + "pine"}
        transform="translate(69 508) scale(2.45)"
      />
      <use
        href={"#" + prefix + "pine"}
        transform="translate(140 532) scale(1.78)"
      />
      <use
        href={"#" + prefix + "pine"}
        transform="translate(38 530) scale(1.9)"
      />
    </g>
  );
}
export function Landscape() {
  const prefix = useId();
  return (
    <svg
      className="landscape"
      viewBox="0 0 1440 650"
      preserveAspectRatio="none"
      aria-hidden="true"
    >
      <defs>
        <path
          id={prefix + "pine"}
          d="M0 -100L-5 -79L-2 -81L-10 -65L-5 -67L-15 -50L-8 -52L-19 -34L-12 -37L-22 -17L-14 -20L-26 -5L-2 -9V0H2V-9L24 -6L14 -21L21 -18L10 -38L18 -35L8 -54L14 -51L4 -69L10 -66L2 -82L5 -80Z"
        />
        <path
          id={prefix + "bird"}
          d="M0 0 Q10 -3 17 5 Q23 -5 36 -6 Q24 -1 18 10 Q11 2 0 0"
        />
        <linearGradient id={prefix + "lake"} x2="0" y2="1">
          <stop stopColor="var(--mist)" />
          <stop offset="1" stopColor="var(--water)" />
        </linearGradient>
        <filter id={prefix + "grain"}>
          <feTurbulence
            type="fractalNoise"
            baseFrequency=".68"
            numOctaves="3"
            stitchTiles="stitch"
          />
        </filter>
      </defs>
      <g className="clouds" fill="var(--mist)" opacity=".75">
        <path d="M0 166 Q36 148 82 158 Q135 121 180 160 Q211 156 221 170 L361 182 H0Z" />
        <path d="M1074 212 L1190 200 Q1214 182 1260 190 Q1340 126 1395 182 L1440 176V212Z" />
        <path d="M106 229 L218 221 L280 226 L391 229Z" />
      </g>
      <g className="flock" fill="var(--ink)">
        <use
          href={"#" + prefix + "bird"}
          transform="translate(1095 125) rotate(-11)"
        />
        <use
          href={"#" + prefix + "bird"}
          transform="translate(1154 89) scale(.72) rotate(14)"
        />
        <use
          href={"#" + prefix + "bird"}
          transform="translate(1178 151) scale(.53)"
        />
        <use
          href={"#" + prefix + "bird"}
          transform="translate(381 179) scale(.55)"
        />
      </g>
      <path
        fill="var(--far)"
        d="M0 253L101 217L164 268L188 261L240 284L319 238L370 277L396 274L536 340L615 322L789 354L914 304L963 313L1107 221L1148 242L1183 231L1249 278L1346 205L1393 227L1440 215V462H0Z"
      />
      <path
        fill="var(--mist)"
        opacity=".52"
        d="M1107 221L1038 296L1103 252L1125 264L1116 242L1148 242ZM319 238L240 284L300 266L319 271L312 257L356 280Z"
      />
      <path
        fill="var(--mid)"
        d="M0 225L49 245L127 306L166 297L277 343L395 301L509 363L639 401L870 393L1052 304L1088 320L1201 283L1254 309L1332 254L1440 232V453H0Z"
      />
      <path
        fill="var(--near)"
        d="M0 276Q112 298 221 364T625 435H837Q979 374 1080 372T1301 320L1440 269V457H0Z"
      />
      <path fill={"url(#" + prefix + "lake)"} d="M0 435H1440V650H0Z" />
      <g className="ripples" fill="var(--mist)" opacity=".8">
        {Array.from({ length: 40 }, (_, i) => (
          <rect
            key={i}
            x={(i * 173) % 1400}
            y={440 + ((i * 47) % 205)}
            width={20 + ((i * 37) % 124)}
            height="2"
            rx="1"
          />
        ))}
      </g>
      <g fill="var(--forest)">
        <Pines prefix={prefix} />
        <Pines prefix={prefix} right />
      </g>
      <path
        fill="var(--shore)"
        d="M0 431 Q107 509 215 531T502 650H0ZM1440 460Q1330 510 1222 549T952 650H1440Z"
      />
      <g fill="var(--shore)">
        <use
          href={"#" + prefix + "pine"}
          transform="translate(10 546) scale(3.6)"
        />
        <use
          href={"#" + prefix + "pine"}
          transform="translate(1420 537) scale(3.9)"
        />
        <use
          href={"#" + prefix + "pine"}
          transform="translate(1340 563) scale(2.15)"
        />
      </g>
      <rect
        width="100%"
        height="100%"
        filter={"url(#" + prefix + "grain)"}
        opacity=".13"
      />
    </svg>
  );
}
