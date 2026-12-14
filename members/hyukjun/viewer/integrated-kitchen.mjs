// C1 좌표의 카운터 안에 들어가는 장비만 붙박이로 취급한다.
export function localPoint(counter, point) {
  const a=(counter.rot_z || 0)*Math.PI/180;
  const dx=point[0]-counter.center[0],dy=point[1]-counter.center[1];
  return [dx*Math.cos(a)+dy*Math.sin(a),-dx*Math.sin(a)+dy*Math.cos(a)];
}
export function integratedUnits(counter, equipment) {
  return equipment.filter(e => {
    if(e.region!=='under_counter' || e.kind==='waste_bin')return false;
    const [x,y]=localPoint(counter,e.center);
    const r=((e.rot_z||0)-(counter.rot_z||0))*Math.PI/180;
    const w=Math.abs(Math.cos(r))*e.size[0]+Math.abs(Math.sin(r))*e.size[1];
    const d=Math.abs(Math.sin(r))*e.size[0]+Math.abs(Math.cos(r))*e.size[1];
    return Math.abs(x)+w/2<=counter.size[0]/2+.01 &&
      Math.abs(y)+d/2<=counter.size[1]/2+.01;
  });
}
export function customerSide(counter,units) {
  const appliance=units.find(e=>e.kind!=='waste_bin');
  if(!appliance)return 1;
  // 장비 문이 향하는 직원 면의 반대편만 막는다. 카운터 180도 반전도 처리.
  const r=((appliance.rot_z||0)-(counter.rot_z||0))*Math.PI/180;
  return Math.cos(r)>0?-1:1;
}
export function sinkCutouts(counter,equipment) {
  return integratedUnits(counter,equipment).filter(e => ['bar_sink','hand_sink'].includes(e.kind))
    .map(e => ({center:localPoint(counter,e.center),width:e.size[0]-.06,depth:e.size[1]-.08}));
}
export function isSinkUpperPart(name) {
  return /^(rear_drainboard|front_rim|side_rim|basin_|faucet|tap_base|drain|pitcher_rinser)/.test(name);
}
