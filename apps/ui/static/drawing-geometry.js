"use strict";

// Geometry is computed once per viewport and immutable drawing revision.
// The very same paths drive painting, hit testing and image export.
window.opDrawingGeometry=(()=>{
  const catalog={},groups=[];
  const register=(title,rows)=>{
    const entries=rows.map(([kind,label,n=2,shortcut])=>{
      const spec={kind,label,n,shortcut,category:groups.length};
      catalog[kind]=spec;return spec;
    });
    groups.push({title,entries});
  };
  register("Линии, каналы и вилы",[
    ["trend","Линия тренда",2,"T"],["ray","Луч"],["data","Линия данных"],["extended","Удлинённая линия"],
    ["angle","Угол тренда"],["level","Горизонтальная линия",1,"H"],["hRay","Горизонтальный луч",1,"J"],
    ["vertical","Вертикальная линия",1,"V"],["cross","Перекрещенные линии",1,"C"],
    ["parallel","Параллельный канал",3],["regression","Регрессионный канал"],["flat","Плоский верх и низ",3],
    ["diverging","Расходящийся канал",4],["fork","Вилы",3],["schiff","Вилы Шиффа",3],
    ["modified","Модифицированные вилы Шиффа",3],["inside","Внутренние вилы",3]
  ]);
  register("Фибоначчи и Ганн",[
    ["fib","Коррекция Фибоначчи",2,"F"],["extension","Расширение по тренду",3],["fibChannel","Канал Фибоначчи",3],
    ["fibTime","Временные периоды Фибоначчи"],["fibFan","Веерные линии Фибоначчи"],["trendTime","Временные периоды по тренду",3],
    ["fibCircles","Окружности Фибоначчи"],["spiral","Спираль Фибоначчи"],["arcs","Дуги Фибоначчи"],
    ["wedge","Клин Фибоначчи",3],["speedFan","Скоростной веер Фибоначчи"],
    ["gannBox","Коробка Ганна"],["fixedSquare","Фиксированный квадрат Ганна"],["gannSquare","Квадрат Ганна"],["gannFan","Веер Ганна"]
  ]);
  register("Паттерны, волны и циклы",[
    ["xabcd","Паттерн XABCD",5],["cypher","Паттерн Cypher",5],["head","Голова и плечи",7],
    ["abcd","Паттерн ABCD",4],["patternTriangle","Паттерн Треугольник",4],["drives","Три движения",7],
    ["impulse","Волна Эллиотта · импульс",6],["correction","Волна Эллиотта · коррекция",4],
    ["elliottTriangle","Волна Эллиотта · треугольник",6],["doubleWave","Двойная комбинация Эллиотта",4],
    ["tripleWave","Тройная комбинация Эллиотта",6],["cycles","Разделение циклов"],["timeCycles","Циклы времени"],
    ["sine","Синусоида"]
  ]);
  register("Прогноз и измерения",[
    ["long","Длинная позиция",3],["short","Короткая позиция",3],["forecast","Прогноз позиции"],
    ["bars","Шаблон баров",3],["projection","Проекция цены",3],["sector","Сектор",3],
    ["vwap","VWAP с привязкой",1],["profile","Профиль объёма · фиксированный диапазон"],
    ["anchoredProfile","Профиль объёма с привязкой",1],["priceRange","Диапазон цены"],
    ["dateRange","Диапазон времени"],["measure","Диапазон цены и времени"]
  ]);
  register("Кисти, стрелки и фигуры",[
    ["brush","Кисть",0],["marker","Маркер",0],["pointer","Стрелка-указатель"],["arrow","Стрелка"],
    ["up","Стрелка вверх",1],["down","Стрелка вниз",1],["box","Прямоугольник"],["rotated","Вращающийся прямоугольник",3],
    ["path","Траектория",-1],["circle","Окружность"],["ellipse","Эллипс"],["polyline","Ломаная",-1],
    ["triangle","Треугольник",3],["arc","Дуга",3],["curve","Кривая",3],["doubleCurve","Двойная кривая",4]
  ]);
  register("Подписи и изображения",[
    ["text","Текст",1],["note","Заметка",1],["priceNote","Заметка цены"],["label","Метка",1],
    ["table","Таблица",1],["callout","Сноска"],["comment","Комментарий"],["priceLabel","Метка цены",1],
    ["sign","Знак, эмодзи и иконки",1],["flag","Флаг",1],["image","Локальное изображение"],
    ["post","Локальный пост",1],["idea","Локальная идея",1]
  ]);
  const ta=Math.PI*2;
  const clamp=(n,min,max)=>Math.min(max,Math.max(min,n));
  const num=n=>Number.isFinite(n)?Number(n.toPrecision(7)).toString():"—";
  const dist=(a,b)=>Math.hypot(a[0]-b[0],a[1]-b[1]);
  const vec=(a,b)=>[b[0]-a[0],b[1]-a[1]];
  const add=([x,y],[u,v],k=1)=>[x+u*k,y+v*k];
  const lerp=(a,b,k=.5)=>add(a,vec(a,b),k);
  const fraction=(a,b,p)=>{
    const [dx,dy]=vec(a,b);
    return ((p[0]-a[0])*dx+(p[1]-a[1])*dy)/(dx*dx+dy*dy||1);
  };
  const presets={
    "Классика":[0,.236,.382,.5,.618,.786,1],
    "Расширение":[0,.618,1,1.272,1.618,2.618,4.236],
    "Время":[0,1,2,3,5,8,13,21,34,55,89],
    "Ганн":[0,.125,.25,.375,.5,.625,.75,.875,1],
    "Веер Ганна":[.125,.25,1/3,.5,1,2,3,4,8]
  };
  function standard(kind){
    if(kind==="gannFan")return presets["Веер Ганна"];
    if(kind==="fibTime")return presets["Время"];
    if(kind==="extension")return presets["Расширение"];
    return presets[catalog[kind].category===1&&kind.startsWith("gann")||kind==="fixedSquare"?"Ганн":"Классика"];
  }
  const anchors=d=>d.pts??(catalog[d.kind].n===1?[d.a]:[d.a,d.b]);
  function pin(d,pts){
    const out={...d,a:pts[0],b:pts.at(-1)};
    if(![1,2].includes(catalog[d.kind].n))out.pts=pts;
    return out;
  }
  function locate(g,t){
    const bars=g.bars,n=bars.length;
    let a=0,b=n;
    while(a<b){
      const m=(a+b)>>1;
      if(bars[m].time<t)a=m+1;else b=m;
    }
    if(n===1)return (t-bars[0].time)/60000;
    const i=clamp(a,1,n-1);
    return i-1+(t-bars[i-1].time)/Math.max(1,bars[i].time-bars[i-1].time);
  }
  function timeAt(g,pos){
    const bars=g.bars;
    if(bars.length===1)return Math.round(bars[0].time+pos*60000);
    const i=clamp(Math.floor(pos),0,bars.length-2);
    return Math.round(bars[i].time+(pos-i)*(bars[i+1].time-bars[i].time));
  }
  const toScreen=(g,[t,p])=>[g.x(locate(g,t)),g.y(p)];
  const toValue=(g,[x,y])=>[timeAt(g,g.start+(x-g.x(g.start))/(g.x(g.start+1)-g.x(g.start))),g.invertY(y)];
  function geometry(d,g,extra){
    const kind=d.kind,s=d.style||{},spec=catalog[kind],pts=anchors(d);
    const handles=pts.map(p=>toScreen(g,p)),ops=[];
    const {left:L,right:R,top:T,bottom:B}=g;
    const A=handles[0],C=handles[1]||A,D=handles[2]||C,E=handles[3]||D;
    const [x,y]=A,[u,v]=C,dx=u-x,dy=v-y,len=Math.hypot(dx,dy);
    const p0=pts[0][1],p1=pts[1]?.[1]??p0;
    const i0=locate(g,pts[0][0]),i1=locate(g,pts[1]?.[0]??pts[0][0]);
    const count=Math.abs(Math.round(i1)-Math.round(i0));
    const format=g.format||num;
    const pad=Math.max(9,s.width||0);
    const bounds=[Infinity,Infinity,-Infinity,-Infinity];
    const admit=([a,b])=>{
      bounds[0]=Math.min(bounds[0],a);bounds[1]=Math.min(bounds[1],b);
      bounds[2]=Math.max(bounds[2],a);bounds[3]=Math.max(bounds[3],b);
    };
    handles.forEach(admit);
    function path(points,options={}){
      if(!points.length)return;
      const shape=new Path2D();
      shape.moveTo(...points[0]);points.forEach(p=>{admit(p);shape.lineTo(...p)});
      if(options.fill)shape.closePath();
      ops.push({shape,...options});
    }
    function line(a,b,options={}){
      let from=a,to=b;
      const [vx,vy]=vec(a,b);
      if((options.left||options.right)&&(vx||vy)){
        // Clip the infinite line in parameter space, including vertical rays.
        let min=options.left?-Infinity:0,max=options.right?Infinity:1;
        for(const [p,delta,low,high] of [[a[0],vx,L,R],[a[1],vy,T,B]]){
          if(!delta){if(p<low||p>high)return;continue}
          const r=(low-p)/delta,q=(high-p)/delta;
          min=Math.max(min,Math.min(r,q));max=Math.min(max,Math.max(r,q));
        }
        if(max<min)return;
        from=lerp(a,b,min);to=lerp(a,b,max);
      }
      path([from,to],options);
    }
    function box(a,b,options={}){
      path([a,[b[0],a[1]],b,[a[0],b[1]]],{fill:true,...options});
    }
    function text(value,[px,py],options={}){
      const caption=String(value),font=options.font||s.font||12;
      if(options.detail&&s.details===false)return;
      const w=Math.min(R-L,caption.length*font*.61+8);
      const tx=options.fixed?clamp(px,L,R-w):px,ty=options.fixed?clamp(py,T+font+3,B-5):py;
      const rect=[tx,ty-font-3,w,font+7];
      admit([tx,ty-font-3]);admit([tx+w,ty+4]);
      ops.push({caption,rect,font,...options});
    }
    function arc(center,r1,r2=r1,start=0,end=ta,options={}){
      const shape=new Path2D(),[cx,cy]=center;
      shape.ellipse(cx,cy,Math.abs(r1),Math.abs(r2),0,start,end);
      admit([cx-Math.abs(r1),cy-Math.abs(r2)]);admit([cx+Math.abs(r1),cy+Math.abs(r2)]);
      ops.push({shape,...options});
    }
    function arrow(a,b,size=10,options={}){
      line(a,b,options);
      const t=Math.atan2(b[1]-a[1],b[0]-a[0]);
      const wing=sign=>[b[0]-size*Math.cos(t+sign*.45),b[1]-size*Math.sin(t+sign*.45)];
      path([wing(1),b,wing(-1)],{...options,fill:true,solid:true});
    }
    const dash={dash:[4,4]},band={fill:true,stroke:false};
    const detail={fixed:true,detail:true};
    const direction=Math.atan2(dy,dx);
    const levels=s.levels||standard(kind).map(value=>({value}));
    const range=()=>{
      const bars=extra?.bars||g.bars;
      const first=pts[0][0],last=["vwap","anchoredProfile"].includes(kind)?g.bars[g.end-1].time:pts[1]?.[0]??first;
      const lo=Math.min(first,last),hi=Math.max(first,last);
      return bars.filter(b=>b.time>=lo&&b.time<=hi);
    };
    const delta=p1-p0;
    const diff=num(delta)+(p0?" · "+(100*delta/Math.abs(p0)).toFixed(2)+"%":"");
    const duration=Math.round(Math.abs((pts[1]?.[0]??pts[0][0])-pts[0][0])/1000);
    const parts=[[86400,"д"],[3600,"ч"],[60,"мин"],[1,"с"]];
    let seconds=duration;
    const span=count+" бар. · "+(parts.map(([unit,title])=>{
      const n=Math.floor(seconds/unit);seconds%=unit;
      return n?n+" "+title:"";
    }).filter(Boolean).slice(0,2).join(" ")||"0 с");

    if(extra?.status){text(extra.status,A,{fixed:true});return {handles,ops,bounds}}
    if(spec.category===0){
      const ext={left:s.left,right:s.right};
      switch(kind){
        case "level":case "hRay":case "cross":
          line([kind==="hRay"?x:L,y],[R,y]);text(format(p0),[kind==="hRay"?x:L+3,y-4],detail);
          if(kind==="cross")line([x,T],[x,B]);
          break;
        case "vertical":line([x,T],[x,B]);break;
        case "trend":case "ray":case "extended":case "angle":case "data":
          line(A,C,{left:kind==="extended"||s.left,right:["ray","extended"].includes(kind)||s.right});
          if(kind==="angle"){
            line(A,[x+45,y],dash);arc(A,22,22,Math.min(0,direction),Math.max(0,direction));
            text((-direction*180/Math.PI).toFixed(1)+"°",[x+27,y-5],detail);
          }
          if(kind==="data")text(span+" · "+diff,lerp(A,C),detail);
          break;
        case "regression":{
          const bars=range();
          if(bars.length<2){line(A,C);text("Нужно минимум две свечи",A);break}
          const m=bars.reduce((acc,b)=>acc+b.close,0)/bars.length,mx=(bars.length-1)/2;
          const slope=bars.reduce((acc,b,i)=>acc+(i-mx)*(b.close-m),0)/(bars.length*(bars.length**2-1)/12);
          const predict=i=>m+(i-mx)*slope;
          const sigma=Math.sqrt(bars.reduce((acc,b,i)=>acc+(b.close-predict(i))**2,0)/bars.length)*(s.deviation??2);
          const edge=k=>[toScreen(g,[bars[0].time,predict(0)+k*sigma]),toScreen(g,[bars.at(-1).time,predict(bars.length-1)+k*sigma])];
          const high=edge(1),low=edge(-1);
          path([...high,...low.toReversed()],band);line(...high,ext);line(...low,ext);line(...edge(0),{...dash,...ext});
          text("σ × "+(s.deviation??2)+" · "+num(slope)+"/бар",edge(0)[0],detail);break;
        }
        case "parallel":case "flat":case "diverging":{
          let P=D,Q=E;
          if(kind==="parallel"){
            const offset=vec(lerp(A,C,fraction(A,C,D)),D);
            P=add(A,offset);Q=add(C,offset);
          }else if(kind==="flat"){P=[x,D[1]];Q=[u,D[1]]}
          path([A,C,Q,P],band);line(A,C,ext);line(P,Q,ext);
          line(lerp(A,P),lerp(C,Q),{...dash,...ext});break;
        }
        default:{
          let origin=A;
          if(kind==="schiff")origin=[x,(y+v)/2];
          if(kind==="modified")origin=lerp(A,C);
          // Inside pitchfork runs from the midpoint of the first leg to the third anchor.
          const median=kind==="inside"?vec(lerp(A,C),D):vec(origin,lerp(C,D));
          const center=lerp(C,D);
          line(C,D);line(A,C,dash);
          for(const k of [0,.25,.5,.75,1]){
            const p=lerp(C,D,k);
            line(p,add(p,median),{right:true,...(k===.25||k===.75?dash:{})});
          }
          if(kind==="inside")line(center,add(center,median,-1),dash);
          else line(origin,center);
        }
      }
    }else if(spec.category===1){
      const a2=Math.atan2(D[1]-y,D[0]-x),endAngle=direction+((a2-direction+ta)%ta||ta);
      const square=kind==="fixedSquare";
      const end=square?[u,y+(dy<0?-1:1)*Math.abs(dx)]:C;
      const frame=kind==="gannBox"||square||kind==="gannSquare";
      if(frame){
        box(A,end);
        if(kind!=="gannBox"){
          line(A,end);line([u,y],[x,end[1]]);
          for(const corner of [A,end]){
            line(corner,[lerp(A,end)[0],corner===A?end[1]:y]);
            line(corner,[corner===A?u:x,lerp(A,end)[1]]);
          }
          for(const k of [.25,.5,.75,1])box(lerp(A,end,.5-.5*k),lerp(A,end,.5+.5*k),{...dash,fill:false});
        }
      }else line(A,C,dash);
      if(["wedge","extension","trendTime","fibChannel"].includes(kind))line(kind==="wedge"?A:C,D,dash);
      for(const row of levels){
        const f=row.value,style={color:row.color};
        if(row.hidden)continue;
        if(frame){
          const [px,py]=lerp(A,end,f);
          line([px,y],[px,end[1]],style);line([x,py],[u,py],style);
          text(f,[x,py-2],{...style,detail:true});continue;
        }
        switch(kind){
          case "fib":case "extension":{
            const value=kind==="extension"?(pts[2]?.[1]??p1)+f*delta:p1-f*delta;
            const yy=g.y(value),lo=kind==="extension"?D[0]:Math.min(x,u);
            const hi=kind==="extension"?D[0]+Math.abs(dx):Math.max(x,u);
            line([s.left?L:lo,yy],[s.right?R:hi,yy],style);
            text(f+" · "+format(value),[lo+2,yy-3],{...style,detail:true});break;
          }
          case "fibTime":case "trendTime":{
            const px=(kind==="trendTime"?D[0]:x)+dx*f;
            line([px,T],[px,B],style);text(f,[px+2,T+17],{...style,detail:true});break;
          }
          case "fibChannel":{
            const shift=vec(lerp(A,C,fraction(A,C,D)),D);
            const a=add(A,shift,f);line(a,add(C,shift,f),{...style,left:s.left,right:s.right});
            text(f,a,{...style,detail:true});break;
          }
          case "fibFan":case "speedFan":case "gannFan":{
            const h=[u,y+dy*f];
            line(A,h,{right:true,...style});
            if(kind==="speedFan")line(A,[x+dx*f,v],{right:true,...style});
            text(kind==="gannFan"?num(f)+":1":num(f),h,{...style,detail:true});break;
          }
          case "fibCircles":case "arcs":case "wedge":{
            const radius=Math.abs(len*f);
            if(kind==="wedge")arc(A,radius,radius,direction,endAngle,style);
            else if(kind==="arcs")arc(C,radius,radius,direction+Math.PI*.5,direction+Math.PI*1.5,style);
            else arc(A,radius,radius,0,ta,style);
            break;
          }
          case "spiral":{
            if(f<=0)break;
            const phi=(1+Math.sqrt(5))/2;
            const t=Math.log(f)/Math.log(phi)*Math.PI/2;
            const p=[x+len*f*Math.cos(direction+t),y+len*f*Math.sin(direction+t)];
            line(A,p,{...style,...dash});text(f,p,{...style,detail:true});break;
          }
        }
      }
      if(kind==="spiral"){
        const phi=(1+Math.sqrt(5))/2;
        const points=[];
        for(let i=-240;i<=120;i++){
          const a=i*Math.PI/60,r=len*phi**(2*a/Math.PI);
          points.push([x+r*Math.cos(direction+a),y+r*Math.sin(direction+a)]);
        }
        path(points);
      }
    }else if(spec.category===2){
      if(["cycles","timeCycles","sine"].includes(kind)){
        const period=Math.max(4,Math.abs(dx)),start=x+Math.floor((L-x)/period)*period;
        if(kind==="sine"){
          const wave=[];
          for(let px=L;px<=R;px+=1)wave.push([px,y+dy*Math.sin(ta*(px-x)/(dx||1)/4)]);
          path(wave);
        }else for(let px=start;px<=R;px+=period){
          if(kind==="cycles")line([px,T],[px,B],px===x?{}:dash);
          else arc([px+period/2,y],period/2,Math.max(4,Math.abs(dy)),Math.PI,ta);
        }
      }else{
        const labels={xabcd:"XABCD",cypher:"XABCD",head:["","Левое плечо","","Голова","","Правое плечо",""],
          abcd:"ABCD",patternTriangle:"ABCD",drives:["","1","A","2","B","3",""],
          impulse:"012345",correction:"0ABC",elliottTriangle:"0ABCDE",doubleWave:"0WXY",tripleWave:"0WXYXZ"};
        const harmonic=["xabcd","cypher","abcd","drives"].includes(kind);
        if(harmonic||kind==="head")for(let i=0;i+2<handles.length;i+=2)
          path(handles.slice(i,i+3),{...dash,fill:true});
        if(kind==="head"&&handles[4])line(D,handles[4],{left:true,right:true,...dash});
        if(kind==="cypher"&&handles[4])line(A,handles[4],dash);
        if(kind==="patternTriangle"||kind==="elliottTriangle"){
          line(A,D,{right:true});line(C,E,{right:true});
        }
        path(handles);
        handles.forEach((point,i)=>{
          const tag=labels[kind][i];
          const offset=(handles[i-1]||handles[i+1])?.[1]<point[1]?18:-6;
          if(tag)text((spec.n>4&&!harmonic&&kind!=="head")?"("+tag+")":tag,add(point,[-5,offset]));
          if(i>=2){
            const ratio=(pts[i][1]-pts[i-1][1])/(pts[i-1][1]-pts[i-2][1]);
            if(Number.isFinite(ratio))text(Math.abs(ratio).toFixed(3),lerp(handles[i-1],point),{detail:true});
          }
        });
      }


    }else if(spec.category===3){
      const green="#28c9a5",red="#f36a7a";
      switch(kind){
        case "long":case "short":{
          const side=kind==="long"?1:-1;
          const risk=Math.abs((pts[2]?.[1]??p0-Math.abs(delta)/2)-p0);
          const target=p0+side*Math.abs(delta),stop=p0-side*risk;
          const riskCash=(s.capital??10000)*(s.risk??1)/100;
          const qty=s.qty>0?s.qty:risk>0?riskCash/risk:0;
          const loss=risk*qty,gain=Math.abs(delta)*qty;
          const yy=g.y(target),sy=g.y(stop),right=Math.max(x+18,u,D[0]);
          box(A,[right,yy],{color:green,alpha:.22});box(A,[right,sy],{color:red,alpha:.22});
          line(A,[right,y]);
          text("TP "+format(target)+"  +"+num(gain),[x,yy+(side>0?-4:15)],{color:green,fixed:true});
          text("SL "+format(stop)+"  −"+num(loss),[x,sy+(side>0?15:-4)],{color:red,fixed:true});
          text("Вход "+format(p0)+" · Объём "+num(qty)+" · R/R "+num(gain/loss),[x,y-3],detail);
          break;
        }
        case "forecast":
          arrow(A,C);line([u,y],C,dash);line(A,[u,y],dash);
          text(format(p1)+" · "+diff,C,detail);break;
        case "bars":{
          const source=range();
          if(!source.length){text("Нет свечей в диапазоне",A);break}
          const high=source.reduce((n,bar)=>Math.max(n,bar.high),-Infinity);
          const low=source.reduce((n,bar)=>Math.min(n,bar.low),Infinity);
          box([x,g.y(high)],[u,g.y(low)],{...dash});
          const shift=(pts[2]?.[1]??p1)-source[0].open;
          const step=g.x(1)-g.x(0),width=Math.max(1,step*.65);
          source.forEach((b,i)=>{
            const xx=D[0]+step*i,style={color:b.close>=b.open?green:red};
            if(xx<L-width||xx>R+width)return;
            line([xx,g.y(b.low+shift)],[xx,g.y(b.high+shift)],style);
            box([xx-width/2,g.y(b.open+shift)],[xx+width/2,g.y(b.close+shift)],{...style,solid:true});
          });break;
        }
        case "projection":{
          const q=add(D,vec(A,C));
          path([A,C,D],dash);arrow(D,q);
          line([D[0],q[1]],[q[0]+25,q[1]],dash);
          text(format((pts[2]?.[1]??p1)+delta),q,detail);break;
        }
        case "sector":{
          const end=Math.atan2(D[1]-y,D[0]-x);
          const theta=(end-direction+ta)%ta;
          const points=Array.from({length:91},(_,i)=>[x+len*Math.cos(direction+theta*i/90),y+len*Math.sin(direction+theta*i/90)]);
          path([A,...points],{fill:true});text(num(theta*360/ta)+"°",lerp(A,points[45]),detail);break;
        }
        case "vwap":case "profile":case "anchoredProfile":{
          const bars=range().filter(b=>Number.isFinite(b.high)&&Number.isFinite(b.low)&&Number.isFinite(b.close)&&b.volume>0);
          if(!bars.length){text("Нет данных об объёме",A,{fixed:true});break}
          if(kind==="vwap"){
            let cost=0,volume=0;
            const values=[];
            for(const b of bars){
              cost+=(b.high+b.low+b.close)/3*b.volume;volume+=b.volume;
              if(b.time>=g.bars[g.start].time)values.push(toScreen(g,[b.time,cost/volume]));
            }
            path(values);text("VWAP "+format(cost/volume),values.at(-1)||A,detail);
          }else{
            const n=clamp(s.bins||24,4,100),buckets=new Float64Array(n);
            let min=Infinity,max=-Infinity;
            for(const b of bars){min=Math.min(min,b.low);max=Math.max(max,b.high)}
            const step=(max-min||1)/n;
            // OHLCV has no trades-by-price. Apportion each candle by overlap, conserving its volume.
            for(const b of bars){
              const j=clamp(Math.floor((b.low-min)/step),0,n-1);
              if(b.high===b.low){buckets[j]+=b.volume;continue}
              for(let i=j;i<n&&min+i*step<b.high;i++){
                const overlap=Math.min(b.high,min+(i+1)*step)-Math.max(b.low,min+i*step);
                buckets[i]+=b.volume*Math.max(0,overlap)/(b.high-b.low);
              }
            }
            const peak=Math.max(...buckets),poc=buckets.indexOf(peak);
            const left=Math.max(L,Math.min(x,kind==="profile"?u:R)),width=Math.max(20,(kind==="profile"?Math.abs(dx):R-left)*.5);
            for(let i=0;i<n;i++){
              const yy=g.y(min+i*step),yy2=g.y(min+(i+1)*step);
              box([left,yy],[left+width*buckets[i]/peak,yy2],{alpha:.4,color:i===poc?"#ffc261":undefined});
            }
            const value=min+(poc+.5)*step;
            line([left,g.y(value)],[kind==="profile"?Math.max(x,u):R,g.y(value)],{color:"#ffc261"});
            text("≈ Профиль OHLCV · POC "+format(value),[left,g.y(max)-5],{fixed:true});
          }
          break;
        }
        default:
          box(A,C);
          if(kind!=="dateRange")arrow(A,[x,v]);
          if(kind!=="priceRange")arrow(A,[u,y]);
          text(kind==="dateRange"?span:kind==="priceRange"?diff:span+" · "+diff,[Math.min(x,u),Math.min(y,v)-5],detail);
      }
    }else if(spec.category===4){
      switch(kind){
        case "brush":case "marker":case "path":case "polyline":
          path(handles,kind==="marker"?{width:Math.max(8,s.width||15),opacity:.38}:{});
          if(kind==="path"&&handles.length>1)arrow(handles.at(-2),handles.at(-1));
          break;
        case "arrow":case "pointer":arrow(A,C,kind==="pointer"?18:10,{width:kind==="pointer"?Math.max(4,s.width||5):s.width});break;
        case "up":case "down":arrow([x,y+(kind==="up"?24:-24)],A,12,{width:3,color:s.color||(kind==="up"?"#25c6a2":"#f36273")});break;
        case "box":box(A,C);break;
        case "rotated":{
          const shift=vec(lerp(A,C,fraction(A,C,D)),D);
          path([A,C,add(C,shift),add(A,shift)],{fill:true});break;
        }
        case "circle":arc(A,len,len,0,ta,{fill:true});break;
        case "ellipse":arc(lerp(A,C),dx/2,dy/2,0,ta,{fill:true});break;
        case "triangle":path([A,C,D],{fill:true});break;
        case "arc":{
          const [a,b]=vec(A,D),den=2*(dx*b-dy*a);
          if(Math.abs(den)<.001){path([A,C,D]);break}
          const center=add(A,[(b*len**2-dy*(a*a+b*b))/den,(dx*(a*a+b*b)-a*len**2)/den]);
          const angle=p=>Math.atan2(p[1]-center[1],p[0]-center[0]),r=dist(center,A);
          arc(center,r,r,angle(den>0?A:D),angle(den>0?D:A));break;
        }
        case "curve":case "doubleCurve":{
          const shape=new Path2D();shape.moveTo(...A);
          if(kind==="curve")shape.quadraticCurveTo(...C,...D);
          else shape.bezierCurveTo(...C,...D,...E);
          ops.push({shape});break;
        }
      }
    }else{
      const body=d.text||spec.label,sz=s.font||13;
      const paragraph=(str,origin,opts={})=>str.split("\n").forEach((value,i)=>text(value,add(origin,[0,i*(sz+8)]),{font:sz,...opts}));
      switch(kind){
        case "image":{
          const rect=[Math.min(x,u),Math.min(y,v),Math.max(1,Math.abs(dx)),Math.max(1,Math.abs(dy))];
          ops.push({image:d.image,rect});break;
        }
        case "table":{
          const rows=body.split("\n").slice(0,24).map(t=>t.split(/[\t|;]/).slice(0,12));
          const widths=Array.from({length:Math.max(...rows.map(r=>r.length))},(_,j)=>Math.max(30,...rows.map(r=>(r[j]?.length||1)*sz*.65+12)));
          rows.forEach((r,i)=>{
            let px=x;const py=y+i*(sz+10);
            widths.forEach((w,j)=>{box([px,py],[px+w,py+sz+10]);text(r[j]||"",[px+2,py+sz+3]);px+=w});
          });break;
        }
        case "priceLabel":text(format(p0),A);line(A,[R,y],dash);break;
        case "priceNote":case "callout":case "comment":
          if(kind==="comment")arrow(C,A);else line(A,C);
          if(kind==="callout")line(C,add(C,[30,0]));
          paragraph((kind==="priceNote"?format(p0)+" · ":kind==="comment"?"💬 ":"")+body,C);break;
        case "flag":
          line(A,[x,y-36]);path([[x,y-36],[x+23,y-29],[x,y-21]],{fill:true,solid:true});
          if(d.text)text(d.text,[x+24,y-25]);break;
        case "sign":text(d.text||"★",A,{font:s.font||28,plain:true});break;
        case "label":
          path([A,[x-6,y-9],[x+6,y-9]],{fill:true,solid:true});paragraph(body,[x-10,y-12]);break;
        case "text":paragraph(body,A,{plain:true});break;
        case "note":paragraph("▤ "+body,A);break;
        case "post":paragraph("Локальный пост\n"+body,A);break;
        case "idea":paragraph("💡 Идея · "+format(p0)+"\n"+body,A);break;
      }
    }
    if(d.text&&spec.category!==5)text(d.text,lerp(A,C));
    return {handles,ops,bounds:bounds.map((n,i)=>n+(i<2?-pad:pad))};
  }


  const hits=document.createElement("canvas").getContext("2d");
  const defaultColor="#7aafff";
  function paint(c,geo,d,selected,image){
    const s=d.style||{},opacity=(s.opacity??100)/100;
    c.save();c.lineJoin=c.lineCap="round";
    for(const op of geo.ops){
      const color=op.color||s.color||defaultColor;
      c.globalAlpha=opacity*(op.opacity??1);
      if(op.shape){
        if(op.fill){
          c.fillStyle=op.color||s.fill||color;
          const alpha=c.globalAlpha;
          c.globalAlpha*=op.solid?1:(op.alpha??(s.fillOpacity??14)/100);
          c.fill(op.shape);c.globalAlpha=alpha;
        }
        if(op.stroke!==false){
          c.lineWidth=op.width||s.width||1.6;c.strokeStyle=color;
          c.setLineDash(op.dash||(s.dash==="dashed"?[7,5]:s.dash==="dotted"?[1,4]:[]));
          c.stroke(op.shape);
        }
      }else if(op.rect){
        const [px,py,width,height]=op.rect;
        if(op.image){
          const img=image?.(op.image);
          if(img?.complete&&img.naturalWidth)c.drawImage(img,...op.rect);
          continue;
        }
        if(!op.plain){c.fillStyle=s.fill||"#101b2cee";c.fillRect(...op.rect)}
        c.fillStyle=color;c.font=(s.bold?"bold ":"")+op.font+"px system-ui";
        c.fillText(op.caption,px+3,py+height-5,Math.max(1,width-6));
      }
    }
    if(selected){
      c.globalAlpha=1;c.setLineDash([]);c.lineWidth=1.5;
      c.fillStyle=d.locked?"#ffbb58":"#0c111a";c.strokeStyle="#b6d9ff";
      geo.handles.forEach(([x,y],i)=>{
        if(catalog[d.kind].n===0&&i!==0&&i!==geo.handles.length-1)return;
        c.beginPath();c.arc(x,y,4.5,0,ta);c.fill();c.stroke();
      });
    }
    c.restore();
  }
  function hit(geo,d,p,selected){
    const [x,y]=p,[l,t,r,b]=geo.bounds;
    if(x<l||x>r||y<t||y>b)return null;
    if(selected){
      const i=geo.handles.findIndex((a,k)=>dist(a,p)<9&&(catalog[d.kind].n!==0||k===0||k===geo.handles.length-1));
      if(i>=0)return i;
    }
    for(const op of geo.ops){
      if(op.rect){
        const [px,py,w,h]=op.rect;
        if(x>=px&&y>=py&&x<=px+w&&y<=py+h)return -1;
      }
      if(op.shape){
        hits.lineWidth=Math.max(11,(op.width||d.style?.width||1)+6);
        if(hits.isPointInStroke(op.shape,x,y)||op.fill&&hits.isPointInPath(op.shape,x,y))return -1;
      }
    }
    return null;
  }
  return {catalog,groups,presets,standard,geometry,paint,hit,pin,anchors,locate,timeAt,toScreen,toValue,clamp,dist,defaultColor};
})();
