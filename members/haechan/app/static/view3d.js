// 혁준 viewer(members/hyukjun/viewer)를 iframe 안에 띄움. 진행 화면(upload.html)과 추천 화면(plan.html)이 함께 씀
(function () {
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

  // want: { scene, style, mods }. 다 그려지면 끝남. 안 되면 오류
  async function open(frame, want) {
    const query = new URLSearchParams({ scene: want.scene, style: want.style, mods: want.mods.join(","), ao: "0" });
    frame.src = `/viewer/index.html?${query}`;
    for (let i = 0; i < 120 && !(frame.contentWindow.__ready && frame.contentWindow.__viewer); i++) await sleep(500);
    if (!frame.contentWindow.__ready) throw new Error("viewer");
    const style = frame.contentDocument.createElement("style");
    // 3D 왼쪽 패널·플로팅 선택 상자 모두 숨김 (조작은 앱에서만)
    style.textContent =
      "html,body{overflow:hidden} #app{grid-template-columns:1fr !important; height:100vh !important}" +
      " main{height:100vh; min-height:0; overflow:hidden} #status, #hud, #chat, aside{display:none !important}";
    frame.contentDocument.head.append(style);
    hideDucts(frame.contentWindow.__viewer);
  }

  // 천장 배관(봉 2줄)은 위에서 볼 때 가구를 가려서 앱에서는 안 그림. 장면이 바뀌어도 그리기 직전에 숨김
  function hideDucts(v) {
    const isDuct = (o) => o.isMesh && o.geometry.type === "CylinderGeometry" && o.geometry.parameters.radiusTop === 0.16 &&
      o.geometry.parameters.radialSegments === 20 && o.geometry.parameters.height >= 1;
    const draw = v.composer.render.bind(v.composer);
    v.composer.render = (...args) => {
      v.scene.traverse((o) => { if (isDuct(o)) o.visible = false; });
      return draw(...args);
    };
  }

  window.CafeView3d = { open };
})();
