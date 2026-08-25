import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// Ports are machine facts — another project may own 8000/5173. dev-setup.sh
// records the chosen ones in .env.local and dev.sh exports them.
const API_PORT = process.env.API_PORT ?? "8000";
const WEB_PORT = Number(process.env.WEB_PORT ?? 5173);

export default defineConfig({
  plugins: [react()],
  server: {
    port: WEB_PORT,
    strictPort: true,
    proxy: { "/api": `http://localhost:${API_PORT}` },
  },
});
