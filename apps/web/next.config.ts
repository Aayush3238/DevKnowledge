import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  output: "standalone",
  // API, health, webhooks, docs and openapi.json are proxied at runtime by
  // app/**/route.ts -> lib/proxy.ts using API_UPSTREAM, so the upstream can be
  // configured per environment without rebuilding the Next.js image.
};

export default nextConfig;
