// 사장님께 보이는 오류·진행 문장 (화면 공통)
// 출처: 병수 이슈 #79 초안 (ID 명세 v2.2에 들어갈 예정, 나오면 거기에 맞춤)
// capture·mood_image 문장은 해찬 제안 (#79 댓글)
// 오류 모양: API 문서 v0.3 5.4 {"error": {"code", "reason", "detail"}}. detail 은 개발용이라 화면에 안 씀
(function () {
  const ERROR_TEXT = {
    not_found: "찾을 수 없어요. 처음 화면에서 다시 열어 주세요.",
    bad_input: "입력을 확인해 주세요. 빈 칸이나 형식이 맞지 않는 곳이 있어요.",
    stale: "그사이 배치가 바뀌었어요. 새로 불러온 화면에서 다시 해 주세요.",
    busy: "다른 작업을 하는 중이에요. 잠시 뒤 다시 해 주세요.",
    "not_ready:order": "아직 매장 분석이 끝나지 않았어요. 분석이 끝난 뒤 다시 해 주세요.",
    "not_ready:warming": "준비 중이에요. 잠시 뒤 다시 해 주세요.",
    read_only: "저장된 결과는 바꿀 수 없어요. 새 매장으로 열어서 바꿔 주세요.",
    module_failed: "처리 중에 문제가 생겼어요. 다시 해 보시고, 계속되면 알려 주세요.",
  };

  const STEP_TEXT = {
    building: "건축물대장을 찾고 있어요.",
    quality: "영상으로 매장을 3D로 만들고 있어요.",
    recon: "영상으로 매장을 3D로 만들고 있어요.",
    detect: "영상으로 매장을 3D로 만들고 있어요.",
    vl: "바닥·벽 재질과 부착물을 찾고 있어요.",
    merge: "찾은 내용을 공간으로 정리하고 있어요.",
    llm: "말씀하신 내용을 정리하고 있어요.",
    layout: "가구 배치를 만들고 있어요.",
    acoustic: "소리 울림을 계산하고 있어요.",
    checkup: "점검 항목을 확인하고 있어요.",
    capture: "3D 화면을 찍고 있어요.",
    mood_image: "분위기 참고 이미지를 그리고 있어요. (1장에 3분쯤 걸려요)",
  };

  // 응답 JSON 의 error 로 문장을 고름. 모르는 code 거나 error 가 없으면 fallback (네트워크 오류 등)
  function errorText(data, fallback) {
    const err = data && data.error;
    if (!err || !err.code) return fallback;
    const key = err.reason ? `${err.code}:${err.reason}` : err.code;
    // reason 이 없는 not_ready 는 순서 문장으로 봄
    return ERROR_TEXT[key] || (err.code === "not_ready" ? ERROR_TEXT["not_ready:order"] : null) || ERROR_TEXT[err.code] || fallback;
  }

  // 작업이 failed 로 끝나면 모듈 오류 문장
  const JOB_FAILED_TEXT = ERROR_TEXT.module_failed;

  function stepText(step) {
    return STEP_TEXT[step] || "";
  }

  const PRECOMPUTED_TEXT = "3D 복원과 재질 인식은 미리 계산한 결과예요.";

  // 미리 복원해 둔 매장이면 제목 아래에 표시
  async function showPrecomputedNotice(storeId, extra) {
    if (!storeId) return;
    try {
      const res = await fetch(`/stores/${encodeURIComponent(storeId)}`);
      if (!res.ok) return;
      const store = await res.json();
      const title = document.querySelector("h1");
      if (!store.precomputed || !title || document.getElementById("precomputed-note")) return;
      const note = document.createElement("p");
      note.id = "precomputed-note";
      note.style.cssText = "margin:0 0 16px;padding:8px 12px;background:#efece4;border-radius:8px;font-size:14px;color:#57534e";
      const test = store.precomputed.startsWith("T"); // 합성 시험 공간
      if (test) {
        document.body.classList.add("is-test");
        const lead = document.querySelector("[data-test-lead]");
        if (lead) lead.textContent = lead.dataset.testLead;
      }
      note.textContent = test
        ? [`시험 공간 ${store.precomputed}`, "실제 매장이 아닌 합성 공간이에요.", extra].filter(Boolean).join(" · ")
        : [`매장 ${store.precomputed}`, PRECOMPUTED_TEXT, extra].filter(Boolean).join(" · ");
      const code = document.querySelector("[data-store-code]");
      if (code) code.textContent = `· ${store.precomputed}`;
      const slot = document.querySelector("[data-note-slot]");
      if (slot) slot.prepend(note);
      else title.after(note);
    } catch (_err) {}
  }

  window.CafeMessages = { ERROR_TEXT, STEP_TEXT, JOB_FAILED_TEXT, errorText, stepText, showPrecomputedNotice };
})();
