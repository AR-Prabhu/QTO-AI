/** Private studio: when QTOAI_ENGINE is set (e.g. http://127.0.0.1:8000) the browser talks only to this Next server,
 *  which forwards /qto/* to the engine on the same machine. The engine port never has to be exposed. */
const engine = process.env.QTOAI_ENGINE;
const cloudDev = process.env.QTOAI_CLOUD_DEV;   // local test of the Vercel function (uvicorn api/qto.py)
const nextConfig = {
  reactStrictMode: true,
  images: { unoptimized: true },
  async rewrites() {
    return [...(engine ? [{ source: "/qto/:path*", destination: `${engine}/:path*` }] : []),
      ...(cloudDev ? [{ source: "/api/qto", destination: `${cloudDev}/api/qto` }] : [])];
  },
};
export default nextConfig;
