import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Local web app served by Vite. The Python backend runs separately at
// http://127.0.0.1:8765 and is reached over CORS-enabled HTTP.
export default defineConfig({
  plugins: [react()],
  server: {
    port: 1420,
    strictPort: true,
  },
});
