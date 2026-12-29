import { defineConfig } from "vite";
import tailwindcss from "@tailwindcss/vite";
export default defineConfig({
  envDir: false,
  plugins: [tailwindcss()],
  server: {
    strictPort: true,
    proxy: { "/v1": "http://127.0.0.1:8001" },
    fs: {
      deny: [
        "**/.env*",
        "**/private/**",
        "**/artifacts/**",
        "**/.git/**",
        "**/*.pem",
        "**/*.key",
      ],
    },
  },
});
