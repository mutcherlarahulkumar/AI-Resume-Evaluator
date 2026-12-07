import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// In dev, /api/* is forwarded to FastAPI, so no CORS setup is needed.
export default defineConfig({
  plugins: [react()],
  server: {
    proxy: {
      "/api": {
        target: "http://localhost:8000",
        rewrite: (path) => path.replace(/^\/api/, ""),
      },
    },
  },
});
