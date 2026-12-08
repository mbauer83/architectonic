import { defineConfig } from 'vite'

/**
 * The second build entry: the reader a portable diagram file carries (B101).
 *
 * One script and one stylesheet, no Vue and no chunks, written beside the SPA under `dist/portable-reader/`,
 * where the server reads them to inline into each file it exports (`portable_file.py`). An IIFE, because the
 * file runs it as a classic inline script under a policy that admits it by hash and nothing else. It runs
 * after the main build, which empties `dist/` first, so this one must not.
 */
export default defineConfig({
  build: {
    outDir: 'dist/portable-reader',
    emptyOutDir: false,
    copyPublicDir: false,
    cssCodeSplit: false,
    lib: {
      entry: 'src/portableReader/portableReader.ts',
      formats: ['iife'],
      name: 'PortableReader',
      fileName: () => 'reader.js',
      cssFileName: 'reader',
    },
  },
})
