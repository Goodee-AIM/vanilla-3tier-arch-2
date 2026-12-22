import { useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { DANGER, WARNING } from "../../dashboardConfig.js";
import { getSetName } from "../../utils/setDisplay.js";
import { wearAdviceKey, wearTypeKey } from "../../utils/wearAdvice.js";
import SensorCharts from "../components/SensorCharts.jsx";
import { ImageCard, ImageModal } from "../components/shared.jsx";
import "../styles/process-monitor.css";

const messages = {
  replay: ["센서 재생 시작", "Sensor replay started"],
  waiting: ["재생 종료 · AI 추론 결과 대기", "Replay ended · waiting for inference"],
  image: ["공구 이미지 표시", "Tool image displayed"],
  imageOnly: ["이미지 전용 측정 · 센서 없음", "Image-only measurement · no sensor data"],
  result: ["AI 추론 결과 수신", "Inference result received"],
  recorded: ["저장된 예측 결과 표시", "Stored prediction displayed"],
  error: ["추론 결과 확인 불가", "Inference result unavailable"],
  rejected: ["모델 입력 검증 실패", "Model input rejected"],
  failed: ["추론 실패", "Inference failed"],
};

function ProcessDiagram({ stage, imageOnly, moving, english }) {
  const label = (ko, en) => english ? en : ko;
  const step = ["sensor", "camera", "model"].indexOf(stage);
  return (
    <svg className="aim-process-diagram" viewBox="0 0 960 310" role="img"
      aria-label={label("CNC 가공과 센서 기록, 절삭날 촬영, 마모 추론 공정도", "CNC machining, tool imaging and wear inference")}>
      <defs>
        <pattern id="aim-process-grid" width="22" height="22" patternUnits="userSpaceOnUse">
          <path d="M22 0H0V22" fill="none" stroke="#21364c" />
        </pattern>
        <marker id="aim-process-arrow" markerWidth="8" markerHeight="8" refX="7" refY="4" orient="auto">
          <path d="M0 0 8 4 0 8Z" fill="#adcae0" />
        </marker>
      </defs>
      <rect width="960" height="310" fill="url(#aim-process-grid)" />
      {[0, 1, 2].map((i) => (
        <rect key={i} x={8 + i * 318} y="9" width="305" height="291" rx="8"
          fill={step === i ? "#284862" : "#101f31"} opacity={step === i ? ".48" : ".3"} />
      ))}
      <g fill="#ebf4ff" fontSize="18" fontWeight="700">
        <text x="29" y="39">{label("01  CNC 가공", "01  CNC machining")}</text>
        <text x="346" y="39">{label("02  촬영 위치", "02  Tool imaging")}</text>
        <text x="664" y="39">{label("03  마모 추론", "03  Wear inference")}</text>
      </g>
      <g fill="none" strokeWidth="2" markerEnd="url(#aim-process-arrow)">
        <path d="M155 126V81H440V126" stroke="#ffd081" strokeDasharray="5 6" opacity={step === 1 ? "1" : ".5"} />
        <path d="M227 192H263V270H652V190H690" stroke="#69e2bf" opacity={imageOnly ? ".18" : ".8"} />
        <path d="M587 173H690" stroke="#79cbfc" opacity={step >= 1 ? ".95" : ".4"} />
      </g>
      <text x="288" y="71" fill="#ffd081" textAnchor="middle" fontSize="13">{label("공구 이동 · 공정 연출", "Tool travel · illustration")}</text>
      <path d="M58 235V117H253V235" fill="none" stroke="#587a96" strokeWidth="6" />
      <rect x="84" y="203" width="146" height="33" rx="4" fill="#3e627d" stroke="#86a9bd" />
      <rect x="68" y="240" width="178" height="12" rx="3" fill="#285a62" stroke="#65aaa0" />
      <rect x="47" y="256" width="224" height="16" rx="4" fill="#243b54" stroke="#57778d" />
      <circle cx="99" cy="192" r="6" fill="#69e2bf" />
      <circle cx="222" cy="192" r="6" fill="#69e2bf" />
      <g transform={step >= 1 && !moving ? "translate(440 126)" : step >= 1 ? undefined : "translate(155 126)"}>
        {step >= 1 && moving && (
          <animateMotion key={stage} dur="1.4s" fill="freeze" path="M155 126V81H440V126" />
        )}
        <rect x="-30" y="-8" width="60" height="42" rx="4" fill="#425f78" stroke="#8ca7be" />
        <rect x="-13" y="34" width="26" height="16" rx="3" fill="#7294ab" />
        <path d="M-5 50H6L3 72H-5Z" fill="#c7d8e6" />
      </g>
      <path d="M539 166 440 181V208L539 185Z" fill="#246482" stroke="#74c8f5" opacity={step >= 1 ? ".85" : ".26"} />
      <rect x="530" y="162" width="23" height="34" rx="4" fill="#477e99" stroke="#80b9d1" />
      <rect x="553" y="150" width="57" height="54" rx="6" fill="#234858" stroke="#73b1d1" />
      <path d="M580 204v22h-21m21 0h19" fill="none" stroke="#6b98b1" strokeWidth="4" />
      <text x="530" y="248" fill="#96c8e6" fontSize="13">{label("매크로 카메라", "Macro camera")}</text>
      <rect x="360" y="256" width="153" height="27" rx="5" fill="#153334" stroke="#43796f" />
      <text x="436" y="274" fill="#69e2bf" textAnchor="middle" fontSize="13">{label("센서 CSV · 4채널", "Sensor CSV · 4 channels")}</text>
      <rect x="615" y="137" width="64" height="26" rx="5" fill="#132d44" stroke="#486a86" />
      <text x="647" y="155" fill="#79cbfc" textAnchor="middle" fontSize="13">JPG</text>
      <rect x="690" y="136" width="211" height="96" rx="9" fill="#282641" stroke="#716496" />
      <text x="795" y="170" fill="#c2b7ff" textAnchor="middle" fontSize="18" fontWeight="700">{label("멀티모달 모델", "Multimodal model")}</text>
      <text x="795" y="200" fill="#e8e8fb" textAnchor="middle" fontSize="14">{label("이미지 + 센서", "Image + sensors")}</text>
      {moving && step === 1 && (
        <circle r="5" fill="#79cbfc"><animateMotion dur="1.4s" repeatCount="indefinite" path="M604 173H685" /></circle>
      )}
      {moving && step === 1 && !imageOnly && (
        <circle r="5" fill="#69e2bf"><animateMotion dur="2s" repeatCount="indefinite" path="M227 192H263V270H652V190H685" /></circle>
      )}
    </svg>
  );
}

export default function ProcessMonitor({
  sets, selectedSet, onSelectSet, measurement, channels, cursorSeconds,
  playbackStatus, dataMessage, gatedPlayback, playbackPhase, inferenceState, processPlayback,
}) {
  const { t, i18n } = useTranslation();
  const english = i18n.resolvedLanguage?.startsWith("en");
  const label = (ko, en) => english ? en : ko;
  const [expanded, setExpanded] = useState(false);
  const [reduceMotion, setReduceMotion] = useState(() => window.matchMedia("(prefers-reduced-motion: reduce)").matches);
  const [events, setEvents] = useState([]);
  const seen = useRef(new Set());

  useEffect(() => {
    const media = window.matchMedia("(prefers-reduced-motion: reduce)");
    const update = (event) => setReduceMotion(event.matches);
    media.addEventListener("change", update);
    return () => media.removeEventListener("change", update);
  }, []);

  const { occurrence, mode, sharedStatus, connected } = processPlayback ?? {};
  const offline = connected === false;
  const imageOnly = mode === "image_only" || playbackStatus === "image-only";
  const unavailable = offline || playbackPhase === "unavailable";
  const showImage = !unavailable && (!gatedPlayback || imageOnly || playbackPhase === "waiting" || playbackPhase === "showing");
  const validResult = !unavailable && !imageOnly && Number.isFinite(measurement?.predictedWear)
    && (!gatedPlayback || playbackPhase === "showing");
  const status = validResult ? measurement.status : "pending";
  const stage = unavailable ? "" : playbackPhase === "waiting" || imageOnly ? "camera"
    : playbackPhase === "showing" || validResult ? "model"
    : playbackPhase === "playing" || mode === "sensor" ? "sensor" : "";
  const wearText = validResult ? `${measurement.predictedWear.toFixed(2)} μm` : "";
  const type = validResult && measurement.wearType
    ? t(`wearType.${wearTypeKey(measurement.wearType)}`, { defaultValue: measurement.wearType })
    : "";
  const currentSet = getSetName(selectedSet);
  const measurementId = occurrence?.measurement_id;
  const occurrenceKey = measurementId != null
    ? JSON.stringify([occurrence.session_id, occurrence.playback_generation, occurrence.cycle_number,
      selectedSet, occurrence.position, measurementId])
    : null;
  const filename = showImage ? measurement?.image?.filename : null;
  const notifications = [];
  if (stage === "sensor" && (playbackPhase === "playing" || sharedStatus === "running")) notifications.push("replay");
  if (showImage && measurement?.image?.url) notifications.push(imageOnly ? "imageOnly" : "image");
  if (!unavailable && playbackPhase === "waiting" && !imageOnly) notifications.push("waiting");
  if (validResult) notifications.push(gatedPlayback ? "result" : "recorded");
  if (!unavailable && !validResult && inferenceState && playbackPhase === "showing") {
    notifications.push(inferenceState === "input_rejected" ? "rejected"
      : inferenceState === "failed" ? "failed" : "error");
  }
  const signature = notifications.join(",");

  useEffect(() => {
    if (!occurrenceKey || !signature) return;
    const setLabel = getSetName(selectedSet);
    const observed = [];
    for (const kind of signature.split(",")) {
      const key = `${occurrenceKey}:${kind}`;
      if (seen.current.has(key)) continue;
      seen.current.add(key);
      const detail = kind === "image" || kind === "imageOnly" ? filename
        : kind === "result" || kind === "recorded" ? wearText : "";
      observed.unshift({ key, kind, detail, setLabel, measurementId, at: new Date().toISOString() });
    }
    if (seen.current.size > 360) seen.current = new Set([...seen.current].slice(-240));
    if (observed.length) setEvents((previous) => [...observed, ...previous].slice(0, 80));
  }, [occurrenceKey, signature, filename, wearText, selectedSet, measurementId]);

  return (
    <main className="aim-process">
      <div className="aim-process-head">
        <div>
          <h1>{label("CNC 공정 모니터링", "CNC process monitoring")}</h1>
          <p>{label("공정 애니메이션 · 기존 모니터링 데이터 재생", "Process illustration · monitoring data replay")}</p>
        </div>
        <label>
          <span>{label("공구", "Tool")}</span>
          <select value={selectedSet} onChange={(event) => { setExpanded(false); onSelectSet(Number(event.target.value)); }}>
            {sets.map(({ number }) => <option key={number} value={number}>{getSetName(number)}</option>)}
          </select>
        </label>
      </div>
      <div className="aim-process-layout">
        <div className="aim-process-column">
          <section className="aim-process-panel">
            <h2>{label("공정 및 데이터 흐름", "Process and data flow")}</h2>
            <p>{currentSet}{measurementId == null ? "" : ` · ID ${measurementId}`}</p>
            <div className="aim-process-scroll" tabIndex={0} aria-label={label("공정도 가로 스크롤", "Scroll process diagram")}>
              <ProcessDiagram key={occurrenceKey ?? selectedSet} stage={stage} imageOnly={imageOnly}
                moving={!reduceMotion && !unavailable && sharedStatus === "running"} english={english} />
            </div>
            <p role="status">{unavailable ? label("서버 재생 상태 대기", "Waiting for server playback")
              : imageOnly ? label("이미지 전용 측정", "Image-only measurement")
              : dataMessage || (stage === "camera" ? label("추론 결과를 기다리는 중", "Waiting for inference")
                : stage === "sensor" ? label("센서 재생 중", "Sensor replay") : "")}</p>
          </section>
          <section className="aim-process-panel">
            <h2>{label("현재 측정의 입력 데이터", "Current measurement inputs")}</h2>
            <div className="aim-process-inputs">
              {showImage && measurement?.image ? (
                <ImageCard image={measurement.image} setNumber={selectedSet} onExpand={() => setExpanded(true)} />
              ) : <p className="aim-process-empty">{label("공구 사진 표시 대기", "Waiting for tool image")}</p>}
              {imageOnly ? <p className="aim-process-empty">{label("이 측정은 센서 데이터가 없습니다.", "No sensor data for this measurement.")}</p>
                : <SensorCharts channels={unavailable ? [] : channels} cursorSeconds={cursorSeconds} />}
            </div>
          </section>
        </div>
        <aside className="aim-process-column">
          <section className="aim-process-panel" aria-label={label("공구 마모 판정", "Tool wear assessment")}>
            <h2>{label("공구 마모 판정", "Tool wear assessment")}</h2>
            <p>{currentSet}</p>
            <strong className={`aim-process-wear aim-process-${status}`}>{validResult ? wearText : "—"}</strong>
            {validResult && <p>{status === "normal" ? label("정상", "Normal")
              : status === "warning" ? label("경고", "Warning")
              : status === "danger" ? label("위험", "Danger") : label("판정 대기", "Assessment pending")}</p>}
            <p>{type || (inferenceState ? label("추론 결과 확인 불가", "Inference result unavailable") : label("예측값 대기", "Waiting for prediction"))}</p>
            <p>{label("경고", "Warning")} ≥ {WARNING} μm · {label("위험", "Danger")} ≥ {DANGER} μm</p>
            {validResult && <p className={`aim-process-advice aim-process-${status}`}>{t(wearAdviceKey(status, measurement.wearType))}</p>}
          </section>
          <section className="aim-process-panel">
            <h2>{label("공정 이벤트", "Process events")}</h2>
            <p>{label("현재 화면에서 확인한 이벤트", "Events observed in this view")}</p>
            <ul className="aim-process-events" role="log" aria-live="polite">
              {events.map(({ key, kind, detail, setLabel, measurementId: id, at }) => (
                <li key={key}>
                  <time dateTime={at}>{new Date(at).toLocaleTimeString(english ? "en-GB" : "ko-KR", { hour12: false })}</time>
                  <div><strong>{messages[kind][english ? 1 : 0]}</strong>
                    <p>{setLabel} · ID {id}{detail ? ` · ${detail}` : ""}</p>
                  </div>
                </li>
              ))}
            </ul>
          </section>
        </aside>
      </div>
      {expanded && showImage && measurement?.image && (
        <ImageModal image={measurement.image} setNumber={selectedSet} onClose={() => setExpanded(false)} />
      )}
    </main>
  );
}
