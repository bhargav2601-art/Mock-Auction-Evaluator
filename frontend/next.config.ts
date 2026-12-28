import type { NextConfig } from "next";

const backendProxyUrl = (process.env.BACKEND_API_URL || "").trim().replace(/\/+$/, "");

const nextConfig: NextConfig = {
  async rewrites() {
    // Optional server-side reverse proxy when BACKEND_API_URL is set on Vercel.
    // Direct HTTPS via NEXT_PUBLIC_API_URL is preferred for long-running endpoints.
    if (!backendProxyUrl) return [];
    return [
      {
        source: "/api/:path*",
        destination: `${backendProxyUrl}/api/:path*`,
      },
    ];
  },
};

export default nextConfig;
