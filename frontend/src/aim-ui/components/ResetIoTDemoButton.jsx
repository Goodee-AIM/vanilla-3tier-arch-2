
import { useState } from "react";
import { API_BASE } from "../../dashboardConfig.js";
import { authFetch, getSession } from "../../auth/session.js";

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

export default function ResetIoTDemoButton() {
  const [busy, setBusy] = useState(false);
  const [progress, setProgress] = useState("");

  const session = getSession();

  if (!session?.roles?.includes("aim-admin")) {
    return null;
  }

  const resetDemo = async () => {
    if (busy) return;

    const confirmed = window.confirm(
      "IoT 데모를 초기화하시겠습니까?\n\n" +
      "Batch와 Monitoring 일정이 초기화됩니다.\n" +
      "기존 Measurement, 추론 이력, MinIO 데이터는 보존됩니다."
    );

    if (!confirmed) return;

    setBusy(true);
    setProgress("초기화 명령 생성 중...");

    try {
      const response = await authFetch(
        new URL("/api/measurements/iot-batches/reset", API_BASE),
        {
          method: "POST",
          signal: AbortSignal.timeout(20000),
        }
      );

      const body = await response.json().catch(() => ({}));

      if (!response.ok) {
        throw new Error(body.detail || `HTTP ${response.status}`);
      }

      const commandId = body.command_id;

      if (!commandId) {
        throw new Error("초기화 command_id가 반환되지 않았습니다.");
      }

      const deadline = Date.now() + 180000;

      while (Date.now() < deadline) {
        await sleep(2000);

        const statusResponse = await authFetch(
          new URL(
            `/api/measurements/iot-batches/reset/${commandId}`,
            API_BASE
          ),
          {
            method: "GET",
            signal: AbortSignal.timeout(10000),
          }
        );

        const statusBody = await statusResponse.json().catch(() => ({}));

        if (!statusResponse.ok) {
          throw new Error(
            statusBody.detail || `상태 조회 실패: HTTP ${statusResponse.status}`
          );
        }

        if (statusBody.status === "pending") {
          setProgress("IoT VM의 초기화 명령 수신 대기 중...");
        } else if (statusBody.status === "processing") {
          setProgress("IoT VM 업로더 및 로컬 데이터 초기화 중...");
        } else if (statusBody.status === "completed") {
          setProgress("초기화 완료");

          window.alert(
            "IoT 데모 초기화가 완료되었습니다.\n\n" +
            "IoT VM의 업로더가 재시작되었습니다.\n" +
            "Backend Batch 및 Monitoring 상태가 초기화되었습니다."
          );

          window.location.reload();
          return;
        } else if (statusBody.status === "failed") {
          throw new Error(
            statusBody.error_message || "IoT VM 초기화에 실패했습니다."
          );
        } else {
          throw new Error(
            `알 수 없는 초기화 상태: ${statusBody.status}`
          );
        }
      }

      throw new Error(
        "초기화 응답 대기 시간이 초과되었습니다. " +
        "Backend와 IoT Agent 로그를 확인해 주세요."
      );
    } catch (error) {
      window.alert(`IoT 데모 초기화 실패\n${error.message}`);
    } finally {
      setBusy(false);
      setProgress("");
    }
  };

  return (
    <button
      type="button"
      className="monitoring-restart-trigger"
      disabled={busy}
      onClick={resetDemo}
      title="IoT 데모 데이터 흐름 초기화"
    >
      {busy
        ? progress || "초기화 중..."
        : "IoT 데모 초기화"}
    </button>
  );
}

