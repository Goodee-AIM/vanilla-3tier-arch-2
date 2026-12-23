// DNS 시연 화면을 PC에서 시험할 때만 쓰는 설정. 배포 빌드는 vite.config.js를 그대로 쓴다.
// 실행: npx vite --config vite.dns-test.config.js  (VPN 필요)
// 주의: 화면에서 [장애 생성]을 누르면 운영 주 DNS가 실제로 15초 동안 답하지 않는다.
import { defineConfig, mergeConfig } from 'vite'
import base from './vite.config.js'

export default mergeConfig(base, defineConfig({
  server: {
    host: '127.0.0.1',
    port: 5180,
    strictPort: true,
    proxy: {
      '/api': { target: process.env.DNS_MONITOR || 'http://demo.aim.internal', changeOrigin: true },
    },
  },
}))
