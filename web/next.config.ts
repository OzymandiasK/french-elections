import type { NextConfig } from "next";
import createNextIntlPlugin from "next-intl/plugin";

const withNextIntl = createNextIntlPlugin("./src/i18n/request.ts");

/**
 * Build a strict Content-Security-Policy header (Contract D).
 *
 * Security & CNIL zero-tracker invariants:
 * - Default posture permits ZERO third-party Google/reCAPTCHA hosts.
 * - `https://www.google.com/recaptcha/` and `https://www.gstatic.com/recaptcha/`
 *   are whitelisted ONLY when `NEXT_PUBLIC_RECAPTCHA_SITE_KEY` is explicitly
 *   configured at build/runtime.
 * - `https://www.youtube-nocookie.com` is permitted solely in `frame-src` for
 *   click-to-load D37 video facades.
 * - `img-src 'self' data: blob:` supports engraved WebP portraits, inline SVG
 *   data URIs, and Share Card canvas exports; `font-src 'self' data:` supports
 *   self-hosted `next/font/google` assets with zero external font requests.
 */
function buildContentSecurityPolicy(): string {
  const recaptchaEnabled = Boolean(
    process.env.NEXT_PUBLIC_RECAPTCHA_SITE_KEY?.trim(),
  );
  const isDevelopment = process.env.NODE_ENV === "development";

  const scriptSrc = [
    "'self'",
    "'unsafe-inline'",
    ...(isDevelopment ? ["'unsafe-eval'"] : []),
    ...(recaptchaEnabled
      ? [
          "https://www.google.com/recaptcha/",
          "https://www.gstatic.com/recaptcha/",
        ]
      : []),
  ];

  const connectSrc = [
    "'self'",
    ...(recaptchaEnabled
      ? [
          "https://www.google.com/recaptcha/",
          "https://www.gstatic.com/recaptcha/",
        ]
      : []),
  ];

  const frameSrc = [
    "https://www.youtube-nocookie.com",
    ...(recaptchaEnabled ? ["https://www.google.com/recaptcha/"] : []),
  ];

  return [
    "default-src 'self'",
    `script-src ${scriptSrc.join(" ")}`,
    "style-src 'self' 'unsafe-inline'",
    "img-src 'self' data: blob:",
    "font-src 'self' data:",
    `connect-src ${connectSrc.join(" ")}`,
    `frame-src ${frameSrc.join(" ")}`,
    "object-src 'none'",
    "base-uri 'self'",
    "frame-ancestors 'none'",
    "form-action 'self'",
  ].join("; ");
}

function getSecurityHeaders() {
  return [
    {
      key: "Strict-Transport-Security",
      value: "max-age=63072000; includeSubDomains",
    },
    {
      key: "Content-Security-Policy",
      value: buildContentSecurityPolicy(),
    },
    {
      key: "X-Content-Type-Options",
      value: "nosniff",
    },
    {
      key: "Referrer-Policy",
      value: "strict-origin-when-cross-origin",
    },
    {
      key: "X-Frame-Options",
      value: "DENY",
    },
    {
      key: "Permissions-Policy",
      value: "camera=(), microphone=(), geolocation=(), interest-cohort=()",
    },
  ];
}

const nextConfig: NextConfig = {
  output: "standalone",
  serverExternalPackages: ["@google-cloud/firestore"],
  reactStrictMode: true,
  poweredByHeader: false,
  images: {
    unoptimized: true,
  },
  async headers() {
    const securityHeaders = getSecurityHeaders();
    return [
      {
        source: "/:path*",
        headers: securityHeaders,
      },
      {
        source: "/portraits/:path*",
        headers: [
          ...securityHeaders,
          {
            key: "Cache-Control",
            value: "public, max-age=604800, stale-while-revalidate=86400",
          },
        ],
      },
    ];
  },
};

export default withNextIntl(nextConfig);
