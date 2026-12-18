// [추가] 승인 대기 화면: 확인 결과로 다음 동작 결정
export const CHECK_INTERVAL_MS = 60000;
export const MAX_FAILURES = 2; // 네트워크가 잠깐 끊긴 것과 구분하려고 연속 2번 실패해야 종료

// result: refreshSession() 결과 { ok, session }, failures: 지금까지 연속 실패 수
export function nextStep(result, failures, isPending) {
  if (!result?.ok) {
    const count = failures + 1;
    return { action: count >= MAX_FAILURES ? "ended" : "wait", failures: count };
  }
  if (!result.session) return { action: "ended", failures: 0 };
  return { action: isPending(result.session.roles) ? "wait" : "approved", failures: 0 };
}
