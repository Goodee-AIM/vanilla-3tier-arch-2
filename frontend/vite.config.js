import { fileURLToPath } from "node:url"
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react()],
  build: {
    rolldownOptions: {
      input: {
        dashboard: fileURLToPath(new URL("./index.html", import.meta.url)),
        wearpointProcess: fileURLToPath(new URL("./CNC_WearPoint_Process_Live.html", import.meta.url)),
        mlops: fileURLToPath(new URL("./mlops.html", import.meta.url)),
        node: fileURLToPath(new URL("./node.html", import.meta.url)),
        main: fileURLToPath(new URL("./main.html", import.meta.url)),
        lb: fileURLToPath(new URL("./lb.html", import.meta.url)),
        dns: fileURLToPath(new URL("./dns.html", import.meta.url)),
        monitor: fileURLToPath(new URL("./monitor.html", import.meta.url)),
      },
    },
  },
})