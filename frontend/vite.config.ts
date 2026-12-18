// @lovable.dev/vite-tanstack-config already includes the following — do NOT add them manually
// or the app will break with duplicate plugins:
//   - TanStack devtools (dev-only, first), tanstackStart, viteReact, tailwindcss, tsConfigPaths,
//     nitro (build-only using cloudflare as a default target), VITE_* env injection, @ path alias,
//     React/TanStack dedupe, error logger plugins, and sandbox detection (port/host/strictPort).
// Never set ssr.external or resolve.external: the Worker has no runtime module resolution, so
// the build fails. Never add compression (compressPublicAssets, vite-plugin-compression):
// hosting already compresses at the edge.
// You can pass additional config via defineConfig({ vite: { ... }, etc... }) if needed.
import { defineConfig } from "@lovable.dev/vite-tanstack-config";

export default defineConfig({
  tanstackStart: {
    // Redirect TanStack Start's bundled server entry to src/server.ts (our SSR error wrapper).
    // nitro/vite builds from this
    server: { entry: "server" },
    // `SPA_BUILD=1 npm run build` (used by the Dockerfile) emits a static index.html
    // shell plus assets instead of an SSR server, so the FastAPI backend can serve it.
    ...(process.env["SPA_BUILD"] ? { spa: { enabled: true } } : {}),
  },
  vite: {
    server: {
      // In dev, the HTTP client calls same-origin /api (VITE_API_URL unset), and this
      // forwards it to the FastAPI backend (`make run` in ../backend). No CORS needed.
      proxy: {
        "/api": process.env["BACKEND_URL"] ?? "http://127.0.0.1:8091",
      },
    },
  },
});
