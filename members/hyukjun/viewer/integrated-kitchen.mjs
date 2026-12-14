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
// 카운터 끝에 틈 없이 붙고 앞뒤 폭이 같은 쇼케이스 = 카운터와 한 덩어리로 그릴 것 (12.14 혁준). 옛 장면(0.6 m·틈)은 해당 없음
export function joinedShowcases(counter, objects) {
  return (objects || []).filter((o) => {
    if (o.type !== 'showcase' || Math.abs(o.size[1]-counter.size[1])>.02) return false;
    if (Math.abs(Math.sin(((o.rot_z||0)-(counter.rot_z||0))*Math.PI/180))>.01) return false;
    const [x,y]=localPoint(counter,o.center);
    return Math.abs(y)<.02 && Math.abs(Math.abs(x)-(counter.size[0]+o.size[0])/2)<.015;
  });
}
export const SHOWCASE_BASE = .6;  // v3/cake_showcase 유리 아래 몸통 높이
// 주방 가벽(C1 screens)을 카운터 좌표로 바꿈. 앞줄은 카운터 앞면과 같은 면에 놓아 한 덩어리로 보이게 한다.
// → {side: 손님 쪽 부호, joined, panels:[{kind:'front'|'side'|'showcase', a:[x,y], b:[x,y], out:[nx,ny]}]}  a→b 는 바깥면의 선
export function counterScreens(counter, partitions, polygon, showcases = []) {
  const screens=(partitions || []).filter(w=>w.kind==='kitchen' && w.h<=counter.center[2]+counter.size[2]/2+.35);
  if((!screens.length && !showcases.length) || !polygon?.length)return {side:1,joined:false,panels:[]};
  const pts=polygon.map(p=>localPoint(counter,p));
  const mean=i=>pts.reduce((n,p)=>n+p[i],0)/pts.length;
  const side=mean(1)>0?-1:1,midX=mean(0),D=counter.size[1]/2,L=counter.size[0]/2;
  const panels=[];let joined=false;
  for(const w of screens) {
    let a=localPoint(counter,w.p1),b=localPoint(counter,w.p2);
    const T=w.thickness;
    if(Math.abs(a[1]-b[1])<.02 && Math.abs(a[1]-side*(D+T/2))<.03) {
      // 앞줄: 카운터 끝에서 꺾이는 벽의 바깥면까지
      let [x0,x1]=[Math.min(a[0],b[0]),Math.max(a[0],b[0])];
      const turns=x=>screens.some(q=>q!==w && [q.p1,q.p2].some(p=>{
        const [x2,y2]=localPoint(counter,p);return Math.abs(x2-x)<.03 && Math.abs(y2-a[1])<.03;
      }));
      if(turns(x0))x0-=T/2;
      if(turns(x1))x1+=T/2;
      if(Math.abs(x0-L)<.03 || Math.abs(x1+L)<.03)joined=true;
      panels.push({kind:'front',a:[x0,side*D],b:[x1,side*D],out:[0,side],thickness:T});
    } else if(Math.abs(a[0]-b[0])<.02) {
      // 옆: 앞줄 안쪽에서 시작
      const sx=a[0]>midX?1:-1,limit=D-T;
      const ys=[a[1],b[1]].map(y=>side*Math.min(side*y,limit));
      if(Math.abs(ys[0]-ys[1])<.03)continue;
      const x=a[0]+sx*T/2;
      panels.push({kind:'side',a:[x,ys[0]],b:[x,ys[1]],out:[sx,0],thickness:T});
    } else {
      const n=[-(b[1]-a[1]),b[0]-a[0]],m=Math.hypot(...n);
      panels.push({kind:'side',a,b,out:[n[0]/m,n[1]/m],thickness:T});
    }
  }
  for(const o of showcases) {
    const x=localPoint(counter,o.center)[0],w=o.size[0]/2;
    panels.push({kind:'showcase',a:[x-w,side*D],b:[x+w,side*D],out:[0,side],thickness:2*D,top:SHOWCASE_BASE});
    joined=true;
  }
  return {side,joined,panels};
}
export function isSinkUpperPart(name) {
  return /^(rear_drainboard|front_rim|side_rim|basin_|faucet|tap_base|drain|pitcher_rinser)/.test(name);
}
