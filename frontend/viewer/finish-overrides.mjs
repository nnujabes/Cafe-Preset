// 사용자 변경은 스타일 기본값보다 우선. 다른 재질의 스타일 질감을 함께 쓰지 않음.
export function mergeFinish(base, change = {}, colors = {}) {
  const out = { ...base };
  if (change.material) {
    out.material = change.material;
    delete out.texture;
    delete out.look;
    delete out.brighten;
    out.color = null;
  }
  if (change.color) {
    out.color = colors[change.color];
    out.userColor = true;
  }
  return out;
}

export function applyFinishOverrides(base, overrides = {}, colors = {}) {
  return Object.fromEntries(['floor', 'wall', 'ceiling'].map(k => [k, mergeFinish(base[k], overrides[k], colors)]));
}

export function applyLightingSteps(base, steps = {}) {
  const factor = 1.3 ** (steps.brightness || 0);
  return { ...base, ambient: base.ambient * factor, sun: base.sun * factor,
    pendant: base.pendant * factor,
    kelvin: Math.max(2000, Math.min(6500, base.kelvin - 500 * (steps.warmth || 0))) };
}
