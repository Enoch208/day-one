import { defineConfig } from "vite";

export default defineConfig({
  base: "/static/",
  publicDir: false,
  build: {
    outDir: "app/static",
    emptyOutDir: false,
    rolldownOptions: {
      input: { site: "frontend/site.js", owner: "frontend/owner.js" },
      output: {
        entryFileNames: "[name].js",
        chunkFileNames: "[name].js",
        assetFileNames: "[name][extname]",
      },
    },
  },
});
