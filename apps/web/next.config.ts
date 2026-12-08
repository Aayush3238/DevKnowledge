import type { NextConfig } from "next";

// 127.0.0.1 avoids IPv6 ::1 first-resolution delays on Windows dev machines.
const API_UPSTREAM = process.env.API_UPSTREAM ?? "http://127.0.0.1:8000";

const nextConfig: NextConfig = {
  output: "standalone",
  // Same-origin in development: the browser only ever talks to :3000, so the
  // session cookie stays first-party. Production uses path routing at the proxy.
  async rewrites() {
    return [
      { source: "/api/:path*", destination: `${API_UPSTREAM}/api/:path*` },
      { source: "/health/:path*", destination: `${API_UPSTREAM}/health/:path*` },
    ];
  },
};

export default nextConfig;
