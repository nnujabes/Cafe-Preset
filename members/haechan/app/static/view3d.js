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
    turnOnShadows(frame.contentWindow);
  }

  // viewer 는 가벼운 보기에서 그림자를 꺼 둠 → viewer 의 그림자 단추를 앱이 대신 켬.
  // 햇빛이 낮아서 벽이 가구를 다 가리고, 천장 조명(그림자 없음)이 밝아 그림자가 묻힘
  // → 햇빛을 높은 데로 옮겨 밝게, 나머지 빛은 약하게. 장면이 새로 만들어져도 그리기 직전에 한 번만 맞춤
  function turnOnShadows(win) {
    const v = win.__viewer;
    const draw = v.composer.render.bind(v.composer);
    v.composer.render = (...args) => {
      const lights = [];
      v.scene.traverse((o) => { if (o.isLight && !o.userData.appLight) lights.push(o); });
      lights.forEach((o) => {
        o.userData.appLight = true;
        if (o.isPointLight) o.intensity *= 0.45;
        else if (o.isHemisphereLight) o.intensity *= 0.55;
        else if (o.isDirectionalLight) {
          const from = o.position.clone().sub(o.target.position);
          const onFloor = (o.intensity * from.y) / from.length();
          o.position.copy(o.target.position).add(from.set(from.x * 0.75, 14, from.z * 0.75));
          o.intensity = 3.7 * Math.sqrt(onFloor); // 어두운 스타일도 그림자가 보이게
          v.scene.environmentIntensity *= 0.55; // viewer 가 장면을 만들 때마다 새로 정함
        }
      });
      return draw(...args);
    };
    const box = win.document.getElementById("shadow");
    if (!box || box.checked) return;
    box.checked = true;
    box.dispatchEvent(new Event("change"));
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
