// DNS 시연 화면을 PC에서 시험할 때만 쓰는 설정. 배포 빌드는 vite.config.js를 그대로 쓴다.
// 실행 전에 관제 서버 주소를 환경 변수 DNS_MONITOR에 넣는다. 주소가 바뀌어도 이 파일은 고치지 않는다. (VPN 필요)
// 실행: npx vite --config vite.dns-test.config.js
// 주의: 화면에서 [장애 생성]을 누르면 운영 주 DNS가 실제로 15초 동안 답하지 않는다.
import { defineConfig, mergeConfig } from 'vite'
import base from './vite.config.js'

const target = process.env.DNS_MONITOR
if (!target) throw new Error('환경 변수 DNS_MONITOR에 관제 서버 주소를 넣어 주세요.')

export default mergeConfig(base, defineConfig({
  server: {
    host: '127.0.0.1',
    port: 5180,
    strictPort: true,
    proxy: {
      '/api': { target, changeOrigin: true },
    },
  },
}))
