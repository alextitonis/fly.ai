import { defineConfig } from "vite";

// Fly Lab (lab.html, 2026-12-04): the Hugging Face Space demo, "poke a fruit-fly brain". A static page with relative
// paths, so it works at the Space's root. No publicDir: the Space ships its own connectome/ folder next to index.html
// (exported with `python -m flybrain export --web <dir> --sensory-input`, as the notebooks' default FlyBrain).
// npx vite build --config vite.lab.config.ts  ->  dist-lab/ (lab.html is renamed to index.html when uploaded)
export default defineConfig({
  base: "./",
  publicDir: false,
  build: {
    target: "es2022",
    outDir: "dist-lab",
    emptyOutDir: true,
    rollupOptions: { input: { index: "lab.html" } },
  },
  worker: { format: "es" },
});
