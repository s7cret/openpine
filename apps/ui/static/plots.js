"use strict";

// The runtime publishes colors as canonical #RRGGBBAA tokens. Null means
// hidden; do not replace it with the chart's fallback palette.
function drawPinePlot(ctx, series, start, end, x, y, bounds) {
    const style = series.style || "linebr";
    const width = Math.max(1, Math.min(4096, series.linewidth ?? 1.5));
    const colorAt = i => series.colors ? series.colors[i] : series.color;
    const missing = v => v === null || v === undefined || !Number.isFinite(v);
    const markers = style === "circles" || style === "cross";
    const joined = markers && series.join;
    const area = style === "area" || style === "areabr";
    const step = ["stepline", "steplinebr", "stepline_diamond"].includes(style);
    const breaks = ["linebr", "areabr", "steplinebr"].includes(style) || !series.style || joined;
    const histY = () => {
        const base = y(series.histbase ?? 0);
        return style === "areabr" && bounds ? Math.max(bounds.top,Math.min(bounds.bottom,base)) : base;
    };
    if (series.linestyle && ["line","linebr","stepline","stepline_diamond","area"].includes(style)) {
        ctx.setLineDash(series.linestyle === "dashed" ? [6,4] : series.linestyle === "dotted" ? [1,3] : []);
    }
    let previous = Number.isFinite(series.edgeValue)
        ? {x:x(start-1),y:y(series.edgeValue),value:series.edgeValue} : null;
    for (let i = start; i < end; i++) {
        const value = series.values[i], color = colorAt(i);
        if (missing(value)) {
            if (breaks) previous = null;
            continue;
        }
        const point = {x: x(i), y: y(value), value};
        if (color === null || color === undefined) { previous = joined ? null : point; continue; }
        ctx.strokeStyle = color; ctx.fillStyle = color; ctx.lineWidth = width;
        if (style === "columns" || style === "histogram") {
            const barWidth = style === "columns" ? Math.max(1, Math.abs(x(i + 1) - x(i)) * .8) : width;
            const base = histY();
            ctx.fillRect(point.x - barWidth / 2, Math.min(point.y, base), barWidth, Math.abs(base - point.y));
        } else if (markers) {
            if (joined && previous) {
                ctx.lineWidth=1;
                ctx.beginPath();ctx.moveTo(previous.x,previous.y);ctx.lineTo(point.x,point.y);ctx.stroke();
                ctx.lineWidth=width;
            }
            ctx.beginPath();
            if (style === "circles") ctx.arc(point.x, point.y, width + 1, 0, 2 * Math.PI);
            else {
                ctx.moveTo(point.x - width - 1, point.y); ctx.lineTo(point.x + width + 1, point.y);
                ctx.moveTo(point.x, point.y - width - 1); ctx.lineTo(point.x, point.y + width + 1);
            }
            if (style === "circles") ctx.fill(); else ctx.stroke();
        } else if (previous !== null) {
            ctx.beginPath(); ctx.moveTo(previous.x, previous.y);
            if (step) {
                const middle = (previous.x + point.x) / 2;
                ctx.lineTo(middle, previous.y); ctx.lineTo(middle, point.y);
            }
            ctx.lineTo(point.x, point.y);
            if (area) {
                const base = histY();
                ctx.lineTo(point.x,base);ctx.lineTo(previous.x,base);ctx.closePath();ctx.fill();
                if (style === "area" && series.linestyle) {
                    ctx.beginPath();ctx.moveTo(previous.x,previous.y);ctx.lineTo(point.x,point.y);ctx.stroke();
                }
            } else ctx.stroke();
            if (style === "stepline_diamond" && previous.value !== value) {
                drawSignalShape(ctx,"diamond",point.x,point.y,width+1);
            }
        }
        previous = point;
    }
    // Draw point markers after segments so the following bar's segment cannot
    // repaint the preceding marker with a different color.
    if (end - start <= 20 && series.kind !== "hline" &&
        !["columns","histogram","circles","cross","areabr","steplinebr","stepline_diamond"].includes(style)) {
        for (let i=start;i<end;i++) {
            const color=colorAt(i),value=series.values[i];
            if (missing(value)||color===null||color===undefined) continue;
            ctx.fillStyle=color;ctx.beginPath();ctx.arc(x(i),y(value),2.5,0,2*Math.PI);ctx.fill();
        }
    }
    if (series.trackPoint && end > start) {
        const {value,color}=series.trackPoint, height=y(value);
        ctx.strokeStyle=color;ctx.lineWidth=1;ctx.setLineDash([1,3]);
        ctx.beginPath();ctx.moveTo(bounds?.left??x(start),height);
        ctx.lineTo(bounds?.right??x(end-1),height);ctx.stroke();
    }
}

function pineDisplays(layer, destination) {
    return Array.isArray(layer.display) ? layer.display.includes(destination) : layer.display !== "none";
}

function isPineLayerHidden(layer) {
    return layer.hiddenLine || !pineDisplays(layer,"pane");
}

function pineValuePlots(layers, version) {
    if (version < 5 || version > 6 || !Number.isInteger(version)) return [];
    return layers.filter(layer => !layer.hiddenLine && (layer.kind === "plot" || isPineOHLC(layer) ||
        isPineMarker(layer) || (!layer.kind && (!layer.presentation_schema ||
            layer.presentation_schema === "openpine.plot-presentation.1"))));
}

function pineScaleDestination(layer, overlay, independent) {
    if (layer.force_overlay === true || layer.kind === "barcolor") return "price";
    return overlay ? (independent ? "script" : "price") : "pane";
}

function pineAxisPlots(plots, overlay, price, independent = false) {
    const destination = price === true ? "price" : price === false ? "pane" : price;
    return plots.filter(layer => !isPineMarker(layer) && pineDisplays(layer,"price_scale") &&
        layer.show_last!==0 && pineScaleDestination(layer,overlay,independent)===destination);
}

function pineLatestValue(layer) {
    if (isPineOHLC(layer)) return Object.hasOwn(layer,"last_close") ? layer.last_close : layer.bars.at(-1)?.close;
    return Object.hasOwn(layer,"last") ? layer.last : layer.values.at(-1);
}

const pineDecimalFormats = new Map();

function pineDecimals(value, precision, fixed = true) {
    const scientific = Math.abs(value) >= 1e21;
    const key = `${precision}/${fixed}/${scientific}`;
    if (!pineDecimalFormats.has(key)) {
        pineDecimalFormats.set(key, new Intl.NumberFormat("ru", {
            minimumFractionDigits: fixed ? precision : 0,
            maximumFractionDigits: precision,
            notation: scientific ? "scientific" : "standard",
        }));
    }
    return pineDecimalFormats.get(key).format(value);
}

function pineVolumeText(value) {
    const suffix = ["", "K", "M", "B", "T"];
    let scaled = value, tier = 0;
    while (tier < suffix.length - 1 && Math.abs(scaled) >= (tier === 0 ? 999.5 : 999.995)) {
        scaled /= 1000;
        tier++;
    }
    return pineDecimals(scaled, tier ? 2 : 0, false) + suffix[tier];
}

function pineNumberFormatting(plan, inheritedPrecision, fallback) {
    if (!plan) return {chart: fallback, plot: fallback};
    const declaration = plan.declaration ?? {};
    const plots = new Map(plan.plots.map(row => [row.output_id, row.style]));
    const render = (value, style) => {
        if (value == null || !Number.isFinite(Number(value))) return fallback(value);
        const format = style?.format ?? declaration.format ?? "inherit";
        const precision = style?.precision ?? declaration.precision;
        if (format === "volume") return pineVolumeText(Number(value));
        if (format === "inherit" && precision == null && inheritedPrecision == null) return fallback(value);
        const places = precision ?? (format === "inherit" ? inheritedPrecision : 2);
        return pineDecimals(Number(value), places) + (format === "percent" ? "%" : "");
    };
    return {chart: value => render(value), plot: (value, layer) => render(value, plots.get(layer.output_id))};
}

function drawPinePriceLabels(ctx, layers, x, top, bottom, low, high, y, format, width=80) {
    const spacing=16, capacity=Math.max(0,Math.floor((bottom-top)/spacing));
    const labels=layers.map(layer=>({layer,value:pineLatestValue(layer)}))
        .filter(label=>Number.isFinite(label.value))
        .map(label=>({...label,at:y(Math.min(high,Math.max(low,label.value)))}))
        .sort((a,b)=>a.at-b.at).slice(0,capacity);
    if (!labels.length) return;
    for (let i=0;i<labels.length;i++)
        labels[i].at=Math.max(top+spacing/2+i*spacing,Math.min(bottom-spacing/2,labels[i].at),
            i===0?top:labels[i-1].at+spacing);
    for (let i=labels.length-1;i>=0;i--)
        labels[i].at=Math.min(labels[i].at,i===labels.length-1?bottom-spacing/2:labels[i+1].at-spacing);
    ctx.save();ctx.textAlign="left";ctx.textBaseline="middle";
    for (const {layer,value,at} of labels) {
        ctx.fillStyle="#17243a";ctx.fillRect(x,at-7,width,14);
        ctx.fillStyle=layer.color||"#c8d7ed";ctx.fillRect(x,at-7,3,14);
        ctx.fillStyle="#f3f6ff";ctx.fillText(format(value,layer),x+6,at,Math.max(1,width-9));
    }
    ctx.restore();
}

const pineCanvasLayout = new WeakMap();

function pineCanvasHorizontal(canvas, centered = false) {
    return pineCanvasLayout.get(canvas) ??
        {left:centered?8:12, right:canvas.getBoundingClientRect().width-85};
}

function pineCanvasFraction(canvas, x, centered = false) {
    const {left,right}=pineCanvasHorizontal(canvas,centered);
    return Math.max(0,Math.min(1,(x-left)/Math.max(1,right-left)));
}

function pineIndependentScale(scale, overlay) {
    return overlay && (scale==="left" || scale==="right");
}

function pineCanvasDomain(series, drawings, lines, boxes, linefills, polylines, axis, ticks) {
    return {series,drawings,lines,boxes,linefills,polylines,axis,ticks};
}

function pineDrawingGeometry(domain, start, end, origin, ordered, forced = null) {
    const inPass = row => forced === null || (row.force_overlay === true) === forced;
    const forcedLines = domain.forcedLines;
    const linefills = forced === null ? domain.linefills : domain.linefills.filter(fill => {
        return (forcedLines.has(fill.line1) && forcedLines.has(fill.line2)) === forced;
    });
    return {
        labels: domain.drawings.filter(label => inPass(label) && label.x >= start && label.x < end),
        strokes: pineLineStrokes(domain.lines.filter(inPass), start, end, origin, ordered),
        channels: pineLineFillPolygons(linefills, domain.lines, start, end, origin, ordered),
        rects: pineBoxRects(domain.boxes.filter(inPass), start, end, origin, ordered),
        contours: pinePolylineGeometry(domain.polylines.filter(inPass), start, end, origin, ordered),
    };
}

function measurePineDomain(domain, {start,end,origin,bars,candles,market,centered,explicit,order,behind}) {
    const series=projectPinePlots(domain.series,start,end,origin);
    let min=Infinity,max=-Infinity;
    const admit=value=>{if(Number.isFinite(value)){min=Math.min(min,value);max=Math.max(max,value);}};
    if(candles)for(let i=start;i<end;i++){admit(bars[i]?.high);admit(bars[i]?.low);}
    for(const layer of series){
        if(!pineDisplays(layer,"pane"))continue;
        if(isPineOHLC(layer)){
            for(const value of pineOHLCPrices(layer,start,end))admit(value);
        }else if(isPineMarker(layer)){
            if(layer.location==="absolute")
                for(const point of signalPoints(layer,start,end))
                    if(!centered&&!explicit || point.color || point.textcolor)admit(point.value);
        }else if(!isSignalLayer(layer)){
            for(let i=start;i<end;i++)admit(layer.values[i]);
            admit(layer.trackPoint?.value);
        }
        if(centered && !explicit && pinePlotHasBaseline(layer))admit(layer.histbase??0);
    }
    if (behind) domain = {...domain, forcedLines: new Set(domain.lines.filter(line => line.force_overlay === true).map(line => line.id))};
    const front=pineDrawingGeometry(domain,start,end,origin,Boolean(order),behind?true:null);
    const back=behind?pineDrawingGeometry(domain,start,end,origin,true,false):null;
    const parts=back?[back,front]:[front];
    const labels=parts.flatMap(part=>part.labels);
    for(const label of labels)if(market||!pineLabelUsesBar(label))admit(label.y);
    for(const part of parts){
        for(const {segment:[,y1,,y2]} of part.strokes){admit(y1);admit(y2);}
        for(const {points} of part.channels)for(const [,value] of points)admit(value);
        for(const rect of part.rects){admit(rect.top);admit(rect.bottom);}
        for(const value of pinePolylinePrices(part.contours))admit(value);
    }
    if(!Number.isFinite(min))for(const value of pineFillScaleValues(series,start,end))admit(value);
    const empty=!Number.isFinite(min)&&!labels.length&&!series.length&&!domain.axis.length;
    if(!Number.isFinite(min)){min=0;max=1;}
    if(min===max){
        const d=explicit||!centered||parts.some(part=>part.strokes.length||part.rects.length)?Math.max(1,Math.abs(min)*.01):1;
        min=Math.max(-Number.MAX_VALUE,min-d);max=Math.min(Number.MAX_VALUE,max+d);
    }
    if(!centered || explicit)for(const layer of series)if(pinePlotHasBaseline(layer))admit(layer.histbase??0);
    const scale=Math.max(1,Math.abs(min),Math.abs(max)),low=min/scale,high=max/scale;
    return {...domain,...front,series,labels,front,back,empty,min,max,scale,low,high};
}

function terminalAxis(domain, top, bottom, pad, manual, scale, reference) {
    const fixed=Number.isFinite(manual?.low)&&Number.isFinite(manual.high)&&manual.low<manual.high;
    if(fixed){
        domain.min=manual.low;
        domain.max=manual.high;
        pad=0;
    }
    // A nonpositive domain (for example a zero-based overlay) needs linear coordinates.
    const log=scale==="log"&&domain.min>0&&Math.log(domain.max)>Math.log(domain.min);
    const percent=scale==="percent"&&Number.isFinite(reference)&&reference!==0;
    const magnitude=Math.max(Math.abs(domain.min),Math.abs(domain.max));
    const forward=log?Math.log:value=>value/magnitude;
    const reverse=log?Math.exp:value=>value*magnitude;
    const lo=forward(domain.min),hi=forward(domain.max);
    const height=bottom-top-2*pad;
    const y=value=>log&&value<=0?bottom+1:top+pad+height*(hi-forward(value))/(hi-lo);
    const invertY=pixel=>reverse(hi-(hi-lo)*(pixel-top-pad)/height);
    const toTick=percent?v=>(v-reference)/Math.abs(reference)*100:v=>v;
    const fromTick=percent?v=>reference+v/100*Math.abs(reference):v=>v;
    const low=invertY(bottom),high=invertY(top);
    const count=Math.max(2,Math.floor((bottom-top)/54));
    const unit=(toTick(high)-toTick(low))/count;
    const base=10**Math.floor(Math.log10(unit));
    const step=base*([1,2,2.5,5,10].find(n=>n*base>=unit)??10);
    const digits=Math.min(12,Math.max(2,1-Math.floor(Math.log10(step))||2));
    const format=percent?v=>toTick(v).toFixed(digits)+"%":domain.ticks;
    const ticks=[];
    if(log){
        for(let i=0;i<count;i++)ticks.push(invertY(top+(i+.5)*(bottom-top)/count));
    }else if(Number.isFinite(step)&&step>0){
        const first=Math.ceil(toTick(low)/step);
        for(let i=0;i<=count+1;i++){
            const value=fromTick((first+i)*step);
            if(y(value)>top+6&&y(value)<bottom-6)ticks.push(value);
        }
    }
    Object.assign(domain,{y,invertY,low,high,ticksToDraw:ticks,format});
}

function terminalGrid(ctx,domains,{left,right,top,bottom,start,end,x},bars,column,grid){
    ctx.font="11px system-ui";
    ctx.textBaseline="middle";
    ctx.fillStyle="#94a3b8";
    ctx.strokeStyle="#1b2533";
    ctx.beginPath();
    for(const domain of domains){
        for(const value of domain.ticksToDraw){
            const yy=domain.y(value);
            if(grid&&domain===domains[0]){
                ctx.moveTo(left,Math.round(yy)+.5);
                ctx.lineTo(right,Math.round(yy)+.5);
            }
            ctx.fillText(domain.format(value),domain.axisX+8,yy,column-12);
        }
    }
    const count=Math.max(1,Math.floor((right-left)/112));
    const stride=Math.max(1,Math.ceil((end-start)/count));
    const labelWidth=Math.min(96,right-left);
    const duration=new Date(bars[end-1]?.time)-new Date(bars[start]?.time);
    ctx.textAlign="center";
    for(let i=start+Math.floor(stride/2);i<end;i+=stride){
        const date=new Date(bars[i]?.time);
        if(!Number.isFinite(date.getTime()))continue;
        const iso=date.toISOString();
        const text=duration<60000?iso.slice(11,19):duration<86400000?iso.slice(11,16):duration<86400000*7?
            iso.slice(8,10)+"."+iso.slice(5,7)+" "+iso.slice(11,16):iso.slice(0,10);
        const xx=Math.round(x(i))+.5;
        if(grid){ctx.moveTo(xx,top);ctx.lineTo(xx,bottom);}
        const labelX=Math.max(left+labelWidth/2,Math.min(right-labelWidth/2,xx));
        ctx.fillText(text,labelX,bottom+14,labelWidth);
    }
    ctx.stroke();
    ctx.beginPath();
    ctx.strokeStyle="#273243";
    ctx.moveTo(left,bottom+.5);ctx.lineTo(right+.5,bottom+.5);ctx.lineTo(right+.5,top);
    ctx.stroke();
}

function terminalLastPrice(ctx,domain,bar,left,right,column,top,bottom){
    const yy=domain.y(bar.close);
    if(!(yy>=top&&yy<=bottom))return;
    const color=bar.close>=bar.open?"#25c6a2":"#f36273";
    ctx.save();
    ctx.strokeStyle=color+"99";
    ctx.setLineDash([3,4]);
    ctx.beginPath();ctx.moveTo(left,yy);ctx.lineTo(right,yy);ctx.stroke();
    ctx.fillStyle=color;
    ctx.fillRect(right,yy-10,column,20);
    ctx.font="600 11px system-ui";ctx.textBaseline="middle";
    ctx.fillStyle="#0c111a";
    ctx.fillText(domain.format(bar.close),right+7,yy,column-12);
    ctx.restore();
}

function drawTerminalClose(ctx,bars,start,end,x,y,bottom,type){
    ctx.save();
    ctx.strokeStyle=ctx.fillStyle="#5797ff";
    ctx.lineWidth=2;
    const width=Math.max(1,(x(start+1)-x(start))*.7);
    if(type==="columns"){
        for(let i=start;i<end;i++){
            const yy=y(bars[i].close);
            ctx.fillStyle=bars[i].close>=(bars[i].open??bars[i-1]?.close??bars[i].close)?"#25c6a2":"#f36273";
            ctx.fillRect(x(i)-width/2,yy,width,Math.max(0,bottom-yy));
        }
        ctx.restore();
        return;
    }
    ctx.beginPath();
    for(let i=start;i<end;i++){
        if(i===start)ctx.moveTo(x(i),y(bars[i].close));
        else{
            if(type==="step")ctx.lineTo(x(i),y(bars[i-1].close));
            ctx.lineTo(x(i),y(bars[i].close));
        }
    }
    ctx.stroke();
    if(end-start===1||type==="points"){
        for(let i=start;i<end;i++){
            ctx.beginPath();ctx.arc(x(i),y(bars[i].close),2.5,0,2*Math.PI);ctx.fill();
        }
    }else if(type==="area"&&end>start){
        ctx.lineTo(x(end-1),bottom);ctx.lineTo(x(start),bottom);
        const paint=ctx.createLinearGradient(0,0,0,bottom);
        paint.addColorStop(0,"#4687ff70");paint.addColorStop(1,"#4687ff04");
        ctx.fillStyle=paint;ctx.fill();
    }
    ctx.restore();
}

function renderPineCanvas(canvas,{primary,script,side,bars,start,end,origin,market,candles,
    centered=false, explicit=false, plotNumber, protection, order, overlay=false}){
    const terminal=globalThis.document?.body?.classList?.contains?.("terminal-on")&&
        (canvas.opDeskOptions||["price-chart","output-chart","live-price-chart","live-output-chart"].includes(canvas.id));
    const config=terminal?(canvas.opDeskOptions??window.opChartOptions??{}):null;
    delete canvas.opGeometry;
    if(terminal&&canvas.id.startsWith("live-")){
        [start,end]=window.opLiveRange?.(canvas,bars)??[start,end];
    }
    const {width:w,height:h}=canvas.getBoundingClientRect();
    if(!w){pineCanvasLayout.delete(canvas);publishPineLabelHits(canvas,[]);return;}
    const ratio=window.devicePixelRatio||1;
    canvas.width=Math.round(w*ratio);canvas.height=Math.round(h*ratio);
    const ctx=canvas.getContext("2d");ctx.scale(ratio,ratio);
    if(terminal){ctx.fillStyle="#0c111a";ctx.fillRect(0,0,w,h);}
    const T=centered?10:12,B=h-(centered?22:25),H=B-T;
    const baseLeft=centered?8:12, column=explicit?Math.min(85,Math.floor(w/3)):85;
    const L=baseLeft+(side==="left"?column:0);
    const R=w-(side==="left"&&!script?baseLeft:column*(script&&side==="right"?2:1));
    pineCanvasLayout.set(canvas,{left:L,right:R});
    if(H<=0||R<=L){publishPineLabelHits(canvas,[]);return;}
    const behind=Boolean(market&&overlay&&order?.behind_chart);
    const options={bars,start,end,origin,market,candles,centered,explicit,order,behind};
    const domains=[measurePineDomain(primary,options)];
    if(script)domains.push(measurePineDomain(script,{...options,candles:false,market:false}));
    if(centered&&domains.every(domain=>domain.empty)){publishPineLabelHits(canvas,[]);return;}
    const allLabels=domains.flatMap(domain=>domain.labels);
    const labelPad=market&&allLabels.some(pineLabelUsesBar)?Math.min(44,H/4):!centered&&candles?18:0;
    const primaryPad=market?Math.max(labelPad,...domains.map(domain=>pineArrowPadding(domain.series,start,end,H))):0;
    for(const [index,domain] of domains.entries()){
        const pad=index===0?Math.min(H/3,primaryPad):0;
        domain.y=value=>T+pad+(1-(value/domain.scale-domain.low)/(domain.high-domain.low))*(H-2*pad);
        // When both axes are on the right, market remains adjacent to the plot.
        domain.axisX=(side==="left"&&(index===1||!script))?baseLeft:
            R+(index===1&&side==="right"?column:0);
    }
    if(terminal){
        // Close-only histories still support every line style and columns.
        if(market&&!candles&&["line","area","step","columns","points"].includes(config.type)){
            domains[0].series=domains[0].series.filter(layer=>!layer.marketSeries);
            candles=true;
        }
        for(const [index,d] of domains.entries()){
            const price=market&&index===0;
            terminalAxis(d,T,B,Math.min(H/3,price?Math.max(primaryPad,H*.08):H*.08),
                index?null:market?config.manual:config.paneManual,price?config.scale:null,bars[start]?.close);
        }
        if(market&&window.opDrawStrategy&&canvas.id==="price-chart"){
            protection=null;
            domains[0].series=domains[0].series.filter(layer=>!layer.protectionSeries);
        }
    }
    const x=centered||terminal?i=>L+(i-start+.5)/Math.max(1,end-start)*(R-L):
        i=>L+(i-start)/Math.max(1,end-start-1)*(R-L);
    const clipLeft=centered&&side!=="left"?L-baseLeft:L;
    ctx.font="10px system-ui";ctx.lineWidth=1;
    if(terminal){
        const {y,low,high,invertY,format}=domains[0];
        canvas.opGeometry={snapLayers:domains[0].series,x,y,top:T,bottom:B,left:L,right:R,start,end,low,high,invertY,format,bars};
        ctx.save();
        terminalGrid(ctx,domains,canvas.opGeometry,bars,column,config.grid!==false);
        ctx.restore();
    }else for(let k=0;k<4;k++){
        const yy=T+H*k/3;
        ctx.strokeStyle=centered?"#263140":"#24303e";
        ctx.beginPath();ctx.moveTo(clipLeft,yy);ctx.lineTo(R,yy);ctx.stroke();
        ctx.fillStyle=centered?"#91a0b4":"#8c9bb0";
        for(const domain of domains){
            const value=(domain.high+(domain.low-domain.high)*k/3)*domain.scale;
            ctx.fillText(domain.ticks(value),domain.axisX+(centered?6:9),
                (explicit?domain.y(value):yy)+(centered?3:4),Math.max(1,column-15));
        }
    }
    ctx.save();ctx.beginPath();ctx.rect(clipLeft,T,R-clipLeft,H);ctx.clip();
    const marketY=domains[0].y;
    const labelHits=[];
    if(order){
        const backgrounds=domains.flatMap(d=>d.series.filter(layer=>isSignalLayer(layer)&&layer.kind==="bgcolor"));
        backgrounds.sort((a,b)=>pineOutputSourcePosition(a)-pineOutputSourcePosition(b));
        drawPineBackgrounds(ctx,backgrounds,start,end,x,T,B);
        const frame={bars,start,end,x,left:clipLeft,right:R,top:T,bottom:B,market,marketY};
        if(behind)drawOrderedPineDepth(ctx,domains,frame,order,true,false,labelHits);
        if(candles){
            const colors=domains[0].series.filter(layer=>isSignalLayer(layer)&&layer.kind==="barcolor");
            colors.sort((a,b)=>pineOutputSourcePosition(a)-pineOutputSourcePosition(b));
            drawPineCandles(ctx,bars,colors,start,end,x,marketY,config,B);
        }
        for(const layer of domains[0].series)
            if(layer.marketSeries)drawPineSeries(ctx,layer,start,end,x,marketY,pineDomainBounds(domains[0],frame));
        drawOrderedPineDepth(ctx,domains,frame,order,behind,true,labelHits);
        for(const layer of domains[0].series)
            if(layer.protectionSeries)drawPineSeries(ctx,layer,start,end,x,marketY,pineDomainBounds(domains[0],frame));
        if(protection)protection(ctx,x,marketY);
    }else{
        for(const d of domains)drawPineBackgrounds(ctx,d.series,start,end,x,T,B);
        for(const d of domains){
            drawPineLineFills(ctx,d.channels,x,d.y);
            drawPineLineFills(ctx,d.contours.fills,x,d.y);
            drawPineBoxes(ctx,d.rects,x,d.y,clipLeft,R);
        }
        if(candles)drawPineCandles(ctx,bars,domains[0].series,start,end,x,marketY,config,B);
        for(const d of domains)drawPineLayers(ctx,d.series,start,end,x,d.y,
            {left:clipLeft,right:R,top:T,bottom:B,low:d.min,high:d.max});
        for(const d of domains)drawPineSignals(ctx,d.series,bars,start,end,x,d.y,T,B,market,marketY);
        if(protection)protection(ctx,x,marketY);
        for(const d of domains){
            drawPineLineStrokes(ctx,d.strokes,x,d.y);
            drawPinePolylineStrokes(ctx,d.contours.strokes,x,d.y);
            labelHits.push(...drawPineLabels(ctx,d.labels,start,end,x,d.y,clipLeft,R,T,B,market,marketY));
        }
    }
    ctx.restore();
    publishPineLabelHits(canvas,labelHits);
    for(const d of domains)drawPinePriceLabels(ctx,d.axis,d.axisX+2,T,B,d.min,d.max,d.y,plotNumber,column-5);
    if(terminal){
        if(market&&start<end){
            terminalLastPrice(ctx,domains[0],bars[end-1],L,R,column,T,B);
            ctx.save();ctx.beginPath();ctx.rect(L,T,R-L,H);ctx.clip();
            if(!canvas.opDeskOptions){window.opDrawStrategy?.(canvas,ctx,canvas.opGeometry);window.opLab?.mark(canvas,ctx,canvas.opGeometry);window.opDebug?.mark?.(canvas,ctx,canvas.opGeometry);}
            ctx.restore();
        }
        return {...canvas.opGeometry,price:domains[0].invertY};
    }
    if(!centered&&start<end){
        const stamp=i=>new Date(bars[i].time).toISOString().slice(0,16).replace("T"," ")+" UTC";
        ctx.fillStyle="#8c9bb0";ctx.fillText(stamp(start),L,h-6);
        ctx.textAlign="right";ctx.fillText(stamp(end-1),R,h-6);
    }
    // Return a transform for the input picker; chart rendering is the authority for padding and scale.
    const {scale,low,high}=domains[0], pad=Math.min(H/3,primaryPad);
    return {left:L,right:R,top:T,bottom:B,x,
        price:y=>(high-(high-low)*(y-T-pad)/(H-2*pad))*scale};
}

const pineCursorBindings = new WeakMap();
const pineValueWindows = new WeakMap();

function pineValueText(layer, index, format, first = layer.firstSignalIndex ?? -Infinity) {
    if (typeof layer.input_text==="string") return layer.input_text;
    const included = index >= first;
    if (isPineOHLC(layer)) {
        const bar = included ? layer.bars[index] : null;
        return [`O ${format(bar?.open,layer)}`,`H ${format(bar?.high,layer)}`,`L ${format(bar?.low,layer)}`,`C ${format(bar?.close,layer)}`].join(" ");
    }
    const value = included ? layer.values[index] : null;
    return format(typeof value === "boolean" ? Number(value) : value,layer);
}

function updatePineValueSurfaces(status, panel, plots, bars, range, canvases, centered, format) {
    if (!status || !panel) return;
    let state = pineValueWindows.get(panel);
    if (!state) {
        state={time:null};
        pineValueWindows.set(panel,state);
    }
    const geometry=canvases.find(canvas=>canvas?.opGeometry)?.opGeometry;
    if(geometry){range=[geometry.start,geometry.end];centered=true;}
    const [start,end]=range;
    const groups=[plots.filter(layer=>pineDisplays(layer,"status_line")),
                  plots.filter(layer=>pineDisplays(layer,"data_window"))];
    state.render=()=>{
        let index=bars.findIndex((bar,i)=>i>=start&&i<end&&bar.time===state.time);
        if (index<0) index=end-1;
        const value=layer=>pineValueText(layer,index,format);
        const title=layer=>layer.title||layer.output_id;
        status.hidden=!groups[0].length;
        panel.hidden=!groups[1].length;
        status.replaceChildren(...groups[0].map(layer=>{
            const row=document.createElement("span");
            row.textContent=`${title(layer)} ${value(layer)}`;
            return row;
        }));
        const stamp=panel.querySelector("time");
        const time=bars[index]?.time;
        stamp.dateTime=stamp.textContent=Number.isFinite(time)?new Date(time).toISOString():"";
        const list=panel.querySelector("dl");
        list.replaceChildren();
        for (const layer of groups[1]) {
            const name=document.createElement("dt"), sample=document.createElement("dd");
            name.textContent=title(layer);sample.textContent=value(layer);list.append(name,sample);
        }
    };
    for (const canvas of canvases) {
        if (!canvas) continue;
        if (!pineCursorBindings.has(canvas)) {
            canvas.addEventListener("pointermove",event=>pineCursorBindings.get(canvas).move(event));
            canvas.addEventListener("pointerleave",()=>pineCursorBindings.get(canvas).clear());
        }
        pineCursorBindings.set(canvas,{
            move(event) {
                if (!groups.some(group=>group.length) || end<=start) return;
                const {left}=canvas.getBoundingClientRect();
                const position=pineCanvasFraction(canvas,event.clientX-left,centered);
                const index=start+Math.min(end-start-1,centered?Math.floor(position*(end-start)):
                    Math.round(position*(end-start-1)));
                const time=bars[index]?.time;
                if (time===state.time) return;
                state.time=time;state.render();
            },
            clear() {if(state.time!==null){state.time=null;state.render();}}
        });
    }
    state.render();
}

function pineTrackPoint(layer) {
    if (!layer.trackprice || isPineLayerHidden(layer) || layer.show_last===0) return null;
    const value=Object.hasOwn(layer,"last") ? layer.last : layer.values.at(-1);
    const color=Object.hasOwn(layer,"last_color") ? layer.last_color : layer.colors?.at(-1);
    return Number.isFinite(value) && color && !color.endsWith("00") ? {value,color} : null;
}

function projectPinePlots(series,start,end,origin=0) {
    return series.map(layer=>{
        const diamond=layer.style==="stepline_diamond";
        if (isSignalLayer(layer) || !diamond && !Object.hasOwn(layer,"offset")) return layer;
        const first=diamond && origin+start>0 ? start-1 : start;
        const values=Array(end).fill(null),colors=Array(end).fill(null);
        let edgeValue=null;
        for (const point of signalPoints(layer,first,end)) {
            if (point.index===start-1) edgeValue=point.value;
            else {
                values[point.index]=point.value;
                colors[point.index]=point.color;
            }
        }
        return {...layer,values,colors,edgeValue,trackPoint:pineTrackPoint(layer)};
    });
}

function pinePlotHasBaseline(layer) {
    return pineDisplays(layer,"pane") && ["histogram","columns","area"].includes(layer.style)
        && (!Object.hasOwn(layer,"offset") || layer.values.some(Number.isFinite));
}

function relativeLevel(level, low, high) {
    const span=high-low;
    const ratio=Number.isFinite(span) ? (level-low)/span : (level/2-low/2)/(high/2-low/2);
    return Math.max(0,Math.min(1,ratio));
}

function gradientColor(bottom, top, fraction) {
    if (fraction<=0) return bottom;
    if (fraction>=1) return top;
    const channels=[1,3,5,7].map(i=>{
        const a=parseInt(bottom.slice(i,i+2),16), b=parseInt(top.slice(i,i+2),16);
        return a+(b-a)*fraction;
    });
    const [r,g,b,a]=channels;
    return `rgba(${r},${g},${b},${a/255})`;
}

function hasPineGradientStops(sample) {
    return sample && Number.isFinite(sample.top_value) && Number.isFinite(sample.bottom_value)
        && (sample.top_color || sample.bottom_color);
}

function verticalFillPaint(ctx, sample, low, high, y) {
    if (!hasPineGradientStops(sample) || low>=high) return null;
    let {top_value:top,bottom_value:bottom,top_color:topColor,bottom_color:bottomColor}=sample;
    if (top<bottom) {
        [top,bottom]=[bottom,top];
        [topColor,bottomColor]=[bottomColor,topColor];
    }
    topColor??=bottomColor.slice(0,7)+"00";
    bottomColor??=topColor.slice(0,7)+"00";
    if (high<=bottom) return bottomColor;
    if (low>=top) return topColor;
    const gradient=ctx.createLinearGradient(0,y(low),0,y(high));
    if (top===bottom) {
        const edge=relativeLevel(top,low,high);
        gradient.addColorStop(0,bottomColor);
        gradient.addColorStop(edge,bottomColor);
        gradient.addColorStop(edge,topColor);
        gradient.addColorStop(1,topColor);
    } else {
        const colorAt=price=>gradientColor(bottomColor,topColor,relativeLevel(price,bottom,top));
        gradient.addColorStop(0,colorAt(low));
        if (bottom>low) gradient.addColorStop(relativeLevel(bottom,low,high),bottomColor);
        if (top<high) gradient.addColorStop(relativeLevel(top,low,high),topColor);
        gradient.addColorStop(1,colorAt(high));
    }
    return gradient;
}

function paintFillSegment(ctx, previous, point, paint, gradient) {
    ctx.fillStyle=paint;ctx.beginPath();ctx.moveTo(previous.x,previous.a);
    const before=previous.a-previous.b, after=point.a-point.b;
    if (gradient && before*after<0) {
        const t=before/(before-after);
        const x=previous.x+(point.x-previous.x)*t, y=previous.a+(point.a-previous.a)*t;
        ctx.lineTo(x,y);ctx.lineTo(previous.x,previous.b);ctx.closePath();
        ctx.moveTo(x,y);ctx.lineTo(point.x,point.b);ctx.lineTo(point.x,point.a);
    } else {
        ctx.lineTo(point.x,point.a);ctx.lineTo(point.x,point.b);ctx.lineTo(previous.x,previous.b);
    }
    ctx.closePath();ctx.fill();
}

function clipPineFillBoundary(vertices, level, keepAbove) {
    const inside=price=>keepAbove ? price>=level : price<=level;
    const clipped=[];
    let previous=vertices.at(-1);
    for (const point of vertices) {
        if (inside(previous[1])!==inside(point[1])) {
            const [left,from]=previous,[right,to]=point;
            const fraction=from<to ? relativeLevel(level,from,to) : 1-relativeLevel(level,to,from);
            clipped.push([left+(right-left)*fraction,level]);
        }
        if (inside(point[1])) clipped.push(point);
        previous=point;
    }
    return clipped;
}

function paintClippedPineFill(ctx, previous, point, paint, x, y, {low,high}) {
    const left=x(previous.index), right=x(point.index);
    const polygon=[[left,previous.a],[right,point.a],[right,point.b],[left,previous.b]];
    const vertices=clipPineFillBoundary(clipPineFillBoundary(polygon,low,true),high,false);
    if (vertices.length<3) return;
    ctx.fillStyle=paint;ctx.beginPath();ctx.moveTo(vertices[0][0],y(vertices[0][1]));
    for (const [px,price] of vertices.slice(1)) ctx.lineTo(px,y(price));
    ctx.closePath();ctx.fill();
}

function* pineFillMasks(series) {
    const outputs = new Map(series.filter(s => s.output_id).map(s => [s.output_id, s]));
    for (const layer of series.filter(s => s.kind === "fill" && !isPineLayerHidden(s))) {
        const [a, b] = (layer.references || []).map(id => outputs.get(id));
        if (a && b) yield {layer, a, b};
    }
}

function* pineFillMaskSegments(layer, a, b, start, end) {
    let previous=null;
    for (let i=Math.max(start,layer.firstSignalIndex??-Infinity);i<end;i++) {
        const av=a.values[i],bv=b.values[i];
        if (!Number.isFinite(av)||!Number.isFinite(bv)) {
            if (!layer.fillgaps) previous=null;
            continue;
        }
        const point={index:i,a:av,b:bv};
        if (previous) yield {previous,point};
        previous=point;
    }
}

// A visible fill can establish the bounds of an otherwise empty pane.
// Only the painted mask contributes here, including with hidden endpoints.
function* pineFillScaleValues(series,start,end) {
    const visible=color=>color && !(color.length===9 && color.endsWith("00"));
    for (const {layer,a,b} of pineFillMasks(series)) {
        if (pineDisplays(a,"pane") && pineDisplays(b,"pane")) continue;
        const gradient=layer.presentation_schema==="openpine.gradient-fill.1";
        for (const {previous,point} of pineFillMaskSegments(layer,a,b,start,end)) {
            if (previous.a===previous.b && point.a===point.b) continue;
            if (gradient) {
                const sample=layer.gradients?.[point.index];
                if (!hasPineGradientStops(sample) || !visible(sample.top_color) && !visible(sample.bottom_color)) continue;
            } else if (!visible(layer.colors?.[point.index])) continue;
            yield previous.a;yield previous.b;yield point.a;yield point.b;
        }
    }
}

function drawPineFill(ctx, {layer,a,b}, start, end, x, y, bounds) {
    const project=point=>({x:x(point.index),a:y(point.a),b:y(point.b)});
    const gradient=layer.presentation_schema==="openpine.gradient-fill.1";
    let lastStops=null,lastPaint=null;
    for (const {previous,point} of pineFillMaskSegments(layer,a,b,start,end)) {
        let paint=layer.colors?.[point.index];
        if (gradient) {
            const sample=layer.gradients?.[point.index];
            if (!sample || !lastStops || sample.top_value!==lastStops.top_value ||
                sample.bottom_value!==lastStops.bottom_value || sample.top_color!==lastStops.top_color ||
                sample.bottom_color!==lastStops.bottom_color) {
                lastPaint=verticalFillPaint(ctx,sample,bounds.low,bounds.high,y);
                lastStops=sample;
            }
            paint=lastPaint;
        }
        if (paint===null || paint===undefined) continue;
        const left=project(previous),right=project(point);
        // Canvas coordinates lose pixel precision above the 24-bit float mantissa.
        // Hidden endpoints may lie far outside the displayed price range.
        if (bounds && [left.a,left.b,right.a,right.b].some(value=>!(Math.abs(value)<2**24)))
            paintClippedPineFill(ctx,previous,point,paint,x,y,bounds);
        else paintFillSegment(ctx,left,right,paint,gradient);
    }
}

function drawPineSeries(ctx, layer, start, end, x, y, bounds) {
    if (layer.kind==="fill"||isPineLayerHidden(layer)||isSignalLayer(layer)) return;
    ctx.save();
    if (layer.kind==="hline") ctx.setLineDash(layer.style==="dashed"?[6,4]:layer.style==="dotted"?[1,3]:[]);
    if (isPineOHLC(layer)) drawPineOHLC(ctx,layer,start,end,x,y);
    else drawPinePlot(ctx,layer,start,end,x,y,bounds);
    ctx.restore();
}

function drawPineLayers(ctx, series, start, end, x, y, bounds) {
    for (const mask of pineFillMasks(series))drawPineFill(ctx,mask,start,end,x,y,bounds);
    for (const layer of series)drawPineSeries(ctx,layer,start,end,x,y,bounds);
}

function pineDomainBounds(domain,{left,right,top,bottom}) {
    return {left,right,top,bottom,low:domain.min,high:domain.max};
}

function pineOutputSourcePosition(layer) {
    // Global Pine outputs carry the admitted source span in the call-site ID.
    return Number(/^call:(\d+):\d+$/.exec(layer.output_id)?.[1]??Number.MAX_SAFE_INTEGER);
}

function drawOrderedPineDepth(ctx, domains, frame, order, split, front, labelHits) {
    const {bars,start,end,x,left,right,top,bottom,market,marketY}=frame;
    const layers=[];
    for(const domain of domains){
        const masks=new Map([...pineFillMasks(domain.series)].map(mask=>[mask.layer,mask]));
        for(const layer of domain.series){
            if(layer.marketSeries||layer.protectionSeries||isPineLayerHidden(layer))continue;
            if(isSignalLayer(layer)&&!isPineMarker(layer))continue;
            const mask=masks.get(layer);
            if(layer.kind==="fill"&&!mask)continue;
            const forced=mask?mask.a.force_overlay===true&&mask.b.force_overlay===true:layer.force_overlay===true;
            if(split&&forced!==front)continue;
            const group=order.explicit_plot_zorder?0:mask?0:layer.kind==="hline"?2:1;
            layers.push({layer,domain,mask,group,source:pineOutputSourcePosition(layer)});
        }
    }
    layers.sort((a,b)=>a.group-b.group||a.source-b.source);
    for(const {layer,domain,mask} of layers){
        const bounds=pineDomainBounds(domain,frame);
        if(mask)drawPineFill(ctx,mask,start,end,x,domain.y,bounds);
        else if(isPineMarker(layer))drawPineSignals(ctx,[layer],bars,start,end,x,domain.y,top,bottom,market,marketY);
        else drawPineSeries(ctx,layer,start,end,x,domain.y,bounds);
    }
    const paintGroup=(rows,paint)=>{
        const drawings=domains.flatMap(domain=>rows(front?domain.front:domain.back).map(row=>({row,y:domain.y})));
        drawings.sort((a,b)=>a.row.id-b.row.id);
        for(const {row,y} of drawings)paint(row,y);
    };
    paintGroup(d=>d.channels,(row,y)=>drawPineLineFills(ctx,[row],x,y));
    paintGroup(d=>d.strokes,(row,y)=>drawPineLineStrokes(ctx,[row],x,y));
    paintGroup(d=>[...d.contours.fills,...d.contours.strokes],(row,y)=>{
        if(row.points)drawPineLineFills(ctx,[row],x,y);
        else drawPinePolylineStrokes(ctx,[row],x,y);
    });
    paintGroup(d=>d.rects,(row,y)=>drawPineBoxes(ctx,[row],x,y,left,right));
    paintGroup(d=>d.labels,(row,y)=>labelHits.push(
        ...drawPineLabels(ctx,[row],start,end,x,y,left,right,top,bottom,market,marketY)));
}

function isSignalLayer(s) {return s.presentation_schema === "openpine.signal-layer.1";}

function splitPineOutputs(layers, overlay, independent = false) {
  const groups = {price:[], pane:[], ...(independent ? {script:[]} : {})}, locations = new Map();
  const destination = layer => groups[pineScaleDestination(layer,overlay,independent)];
  for (const layer of layers) {
    if (layer.kind !== "fill" && layer.output_id) locations.set(layer.output_id, destination(layer));
  }
  for (const layer of layers) {
    if (layer.kind !== "fill") { destination(layer).push(layer); continue; }
    const [a, b] = (layer.references || []).map(id => locations.get(id));
    if (a && a === b) a.push(layer);
  }
  const visible = group => {
    const needed = new Set(group.filter(s => s.kind === "fill" && !isPineLayerHidden(s)).flatMap(s => s.references));
    return group.filter(s => !isPineLayerHidden(s) || needed.has(s.output_id));
  };
  return Object.fromEntries(Object.entries(groups).map(([key,group])=>[key,visible(group)]));
}

function firstSignalIndex(layer, windowStart, total) {
    return Number.isInteger(layer.show_last) && Number.isInteger(total)
        ? Math.max(0,total-layer.show_last)-windowStart : -Infinity;
}

// The selection and offset operate on source indices. Halo indices are
// relative to the same window, including when its prefix lies off-screen.
function signalPoints(s,start,end) {
    const result=[],offset=s.offset||0,first=s.firstSignalIndex??-Infinity;
    const sourceSample=Array.isArray(s.display)&&(s.kind==="plotshape"||s.kind==="plotchar");
    const coordinate=value=>!sourceSample?value:value===true?1:
        value===false||value===0&&s.location!=="absolute"?null:value;
    for(let i=Math.max(0,start-offset,first);i<Math.min(s.values.length,end-offset);i++)
        result.push({index:i+offset,value:coordinate(s.values[i]),color:s.colors?.[i],textcolor:s.textcolors?.[i]});
    for(const p of s.halo||[])if(p.index>=first&&p.index+offset>=start&&p.index+offset<end)
        result.push({...p,index:p.index+offset,value:coordinate(p.value)});
    return result;
}

function isPineMarker(layer) {
    return isSignalLayer(layer) && layer.kind.startsWith("plot");
}

function drawPineBackgrounds(ctx,layers,start,end,x,top,bottom) {
    const width=Math.max(1,Math.abs(x(start+1)-x(start)));
    for(const s of layers)if(isSignalLayer(s)&&s.kind==="bgcolor"&&!isPineLayerHidden(s))
        for(const p of signalPoints(s,start,end))if(p.color){ctx.fillStyle=p.color;ctx.fillRect(x(p.index)-width/2,top,width,bottom-top);}
}

function isPineOHLC(layer) {
    return layer.presentation_schema === "openpine.ohlc-layer.1";
}

function* pineOHLCPrices(layer,start,end) {
    for (let i=Math.max(start,layer.firstSignalIndex??-Infinity);i<end;i++) {
        const bar=layer.bars?.[i];
        if (bar) { yield bar.low; yield bar.high; }
    }
}

function paintPineCandle(ctx,bar,xx,y,width,body,wick,border) {
    ctx.lineWidth=1;
    if (wick) {
        ctx.strokeStyle=wick;
        ctx.beginPath();ctx.moveTo(xx,y(bar.high));ctx.lineTo(xx,y(bar.low));ctx.stroke();
    }
    const left=xx-width/2,top=Math.min(y(bar.open),y(bar.close));
    const height=Math.max(1,Math.abs(y(bar.open)-y(bar.close)));
    if (body) { ctx.fillStyle=body;ctx.fillRect(left,top,width,height); }
    if (border) { ctx.strokeStyle=border;ctx.strokeRect(left,top,width,height); }
}

function drawPineOHLC(ctx,layer,start,end,x,y) {
    const width=Math.max(1,Math.min(14,Math.abs(x(start+1)-x(start))*.65));
    for (let i=Math.max(start,layer.firstSignalIndex??-Infinity);i<end;i++) {
        const bar=layer.bars?.[i];
        if (!bar) continue;
        const xx=x(i);
        if (layer.kind==="plotcandle") {
            paintPineCandle(ctx,bar,xx,y,width,bar.color,bar.wickcolor,bar.bordercolor);
        } else if (bar.color) {
            ctx.strokeStyle=bar.color;ctx.lineWidth=1;
            ctx.beginPath();ctx.moveTo(xx,y(bar.high));ctx.lineTo(xx,y(bar.low));
            ctx.moveTo(xx-width/2,y(bar.open));ctx.lineTo(xx,y(bar.open));
            ctx.moveTo(xx,y(bar.close));ctx.lineTo(xx+width/2,y(bar.close));ctx.stroke();
        }
    }
}

function drawPineCandles(ctx,bars,layers,start,end,x,y,config,bottom) {
    if(["line","area","step","columns","points"].includes(config?.type)){
        drawTerminalClose(ctx,bars,start,end,x,y,bottom,config.type);
        return;
    }
    const colors=new Map();
    for(const s of layers)if(isSignalLayer(s)&&s.kind==="barcolor"&&!isPineLayerHidden(s))
        for(const p of signalPoints(s,start,end))if(p.color!==null&&p.color!==undefined)colors.set(p.index,p.color);
    const width=Math.max(1,Math.min(14,Math.abs(x(start+1)-x(start))*.65));
    for(let i=start;i<end;i++){
        const b=bars[i];if(![b?.open,b?.high,b?.low,b?.close].every(Number.isFinite))continue;
        const color=colors.get(i)||(b.close>=b.open?(config?"#25c6a2":"#5de4c2"):(config?"#f36273":"#ff8e98"));
        if(config?.type==="bars"){
            const xx=x(i);
            ctx.strokeStyle=color;ctx.lineWidth=1.5;
            ctx.beginPath();ctx.moveTo(xx,y(b.high));ctx.lineTo(xx,y(b.low));
            ctx.moveTo(xx-width/2,y(b.open));ctx.lineTo(xx,y(b.open));
            ctx.moveTo(xx,y(b.close));ctx.lineTo(xx+width/2,y(b.close));ctx.stroke();
            continue;
        }
        if(config?.type==="hollow"&&b.close>=b.open){
            const xx=x(i);
            ctx.lineWidth=1;ctx.strokeStyle=color;
            ctx.beginPath();ctx.moveTo(xx,y(b.high));ctx.lineTo(xx,y(b.close));
            ctx.moveTo(xx,y(b.open));ctx.lineTo(xx,y(b.low));ctx.stroke();
            paintPineCandle(ctx,b,xx,y,width,null,null,color);
        }else paintPineCandle(ctx,b,x(i),y,width,color,color,null);
    }
}

function drawSignalShape(ctx,style,xx,yy,r) {
    ctx.beginPath();
    if(style==="circle")ctx.arc(xx,yy,r,0,Math.PI*2);
    else if(style==="cross"||style==="xcross"){
        const d=style==="cross"?0:r;
        if(d){ctx.moveTo(xx-r,yy-r);ctx.lineTo(xx+r,yy+r);ctx.moveTo(xx-r,yy+r);ctx.lineTo(xx+r,yy-r);}
        else{ctx.moveTo(xx-r,yy);ctx.lineTo(xx+r,yy);ctx.moveTo(xx,yy-r);ctx.lineTo(xx,yy+r);}
        ctx.stroke();return;
    }else if(style==="diamond"){ctx.moveTo(xx,yy-r);ctx.lineTo(xx+r,yy);ctx.lineTo(xx,yy+r);ctx.lineTo(xx-r,yy);}
    else if(style==="square")ctx.rect(xx-r,yy-r,r*2,r*2);
    else if(style==="flag"){ctx.moveTo(xx-r,yy+r);ctx.lineTo(xx-r,yy-r);ctx.lineTo(xx+r,yy-r);ctx.lineTo(xx,yy);ctx.lineTo(xx-r,yy);}
    else {
        const up=style.endsWith("up"),d=up?-1:1;
        ctx.moveTo(xx,yy+d*r);ctx.lineTo(xx-r,yy-d*r);
        if(style.startsWith("arrow")){ctx.lineTo(xx-r*.35,yy-d*r);ctx.lineTo(xx-r*.35,yy-d*r*2);ctx.lineTo(xx+r*.35,yy-d*r*2);ctx.lineTo(xx+r*.35,yy-d*r);}
        else if(style.startsWith("label")){ctx.lineTo(xx-r,yy-d*r*2);ctx.lineTo(xx+r,yy-d*r*2);}
        ctx.lineTo(xx+r,yy-d*r);
    }
    ctx.closePath();ctx.fill();
}

function pineArrowHeight(layer,value,paneHeight) {
    const relative = Math.min(1,Math.abs(value)/layer.max_abs);
    const height = layer.minheight+(layer.maxheight-layer.minheight)*relative;
    return Math.min(height,Math.max(1,paneHeight/3-8));
}

function pineArrowPadding(layers,start,end,paneHeight) {
    let padding=0;
    for(const layer of layers)if(isSignalLayer(layer)&&layer.kind==="plotarrow"&&!isPineLayerHidden(layer)&&layer.max_abs>0){
        for(const point of signalPoints(layer,start,end))
            if(point.color&&point.value)padding=Math.max(padding,pineArrowHeight(layer,point.value,paneHeight)+6);
    }
    return padding;
}

function drawPineArrow(ctx,layer,point,bar,x,y,top,bottom,pricePane) {
    if(!point.color||!point.value||!(layer.max_abs>0))return;
    const up=point.value>0, direction=up?1:-1;
    const height=pineArrowHeight(layer,point.value,bottom-top);
    const barPrice=up?bar?.low:bar?.high;
    const tip=pricePane ? y(Number.isFinite(barPrice)?barPrice:bar?.close)+direction*6
        : up ? bottom-6-height : top+6+height;
    if(!Number.isFinite(tip))return;
    const head=Math.min(6,height*.55);
    ctx.save();ctx.lineWidth=1.5;ctx.strokeStyle=point.color;ctx.beginPath();
    ctx.moveTo(x,tip+direction*height);ctx.lineTo(x,tip);
    ctx.moveTo(x-head*.7,tip+direction*head);ctx.lineTo(x,tip);ctx.lineTo(x+head*.7,tip+direction*head);
    ctx.stroke();ctx.restore();
}

function drawPineSignals(ctx,layers,bars,start,end,x,y,top,bottom,pricePane=false,barY=y) {
    const radii={auto:4,tiny:2,small:4,normal:6,large:8,huge:10};
    for(const s of layers)if(isSignalLayer(s)&&s.kind.startsWith("plot")&&!isPineLayerHidden(s)){
        const r=radii[s.size]||4;
        for(const p of signalPoints(s,start,end)){
            if(p.value===null||p.value===undefined||!Number.isFinite(p.value))continue;
            const b=bars[p.index],xx=x(p.index);
            if(s.kind==="plotarrow"){
                drawPineArrow(ctx,s,p,b,xx,barY,top,bottom,pricePane);
                continue;
            }
            const above=s.location==="abovebar"||s.location==="top";
            let yy;
            if(s.location==="absolute")yy=y(p.value);
            else if(pricePane&&s.location==="abovebar")yy=barY(Number.isFinite(b?.high)?b.high:b?.close)-r-8;
            else if(pricePane&&s.location==="belowbar")yy=barY(Number.isFinite(b?.low)?b.low:b?.close)+r+8;
            else yy=above?top+r+8:bottom-r-8;
            if(!Number.isFinite(yy))continue;
            ctx.save();ctx.lineWidth=1.5;
            if(p.color){ctx.fillStyle=ctx.strokeStyle=p.color;
                if(s.kind==="plotshape")drawSignalShape(ctx,s.style,xx,yy,r);
                else if(s.char){ctx.font=`${Math.max(10,r*3)}px system-ui`;ctx.textAlign="center";ctx.textBaseline="middle";ctx.fillText(s.char,xx,yy);}}
            if(s.text&&p.textcolor){ctx.fillStyle=p.textcolor;ctx.font="12px system-ui";ctx.textAlign="center";ctx.textBaseline=above?"bottom":"top";
                const lines=s.text.split("\n");lines.forEach((line,j)=>ctx.fillText(line,xx,yy+(above?-1:1)*(r+5)+j*14-(above?(lines.length-1)*14:0)));}
            ctx.restore();
        }
    }
}
function splitPineDrawings(records, overlay, independent = false) {
  const groups = {price:[], pane:[], ...(independent ? {script:[]} : {})};
  for (const record of records) {
    groups[pineScaleDestination(record,overlay,independent)].push(record);
  }
  return groups;
}

function pineLabelUsesBar(label) {
  return label.yloc === "abovebar" || label.yloc === "belowbar";
}

function pineLabelWindow(labels, bars, offset) {
  const result = [];
  for (const label of labels) {
    const globalX = drawingX(label, "x");
    if (!Number.isFinite(globalX)) continue;
    const x = globalX - offset;
    if (x < 0 || x >= bars.length) continue;
    let y = label.y;
    if (pineLabelUsesBar(label)) {
      const bar = bars[x];
      if (!bar || label.xloc === "bar_time" && label.x !== bar.time) continue;
      const extreme = label.yloc === "abovebar" ? bar.high : bar.low;
      y = Number.isFinite(extreme) ? extreme : bar.close;
    }
    if (Number.isFinite(y)) result.push({...label, x, y});
  }
  return result;
}

function pineLabelAnchorY(yloc, py, pricePane, top, bottom, roomAbove, roomBelow) {
  const gap = 6;
  if (yloc === "abovebar") return pricePane ? py - roomBelow - gap : top + roomAbove + gap;
  if (yloc === "belowbar") return pricePane ? py + roomAbove + gap : bottom - roomBelow - gap;
  return py;
}

function drawPineLabels(ctx, labels, start, end, x, y, left, right, top, bottom, pricePane = true, barY = y) {
  const hits = [];
  if (right <= left || bottom <= top) return hits;
  ctx.save();
  ctx.beginPath();
  ctx.rect(left, top, right - left, bottom - top);
  ctx.clip();
  ctx.textBaseline = "middle";
  for (const label of labels) {
    if (!Number.isFinite(label.x) || label.x < start || label.x >= end || !Number.isFinite(label.y)) continue;
    const px = x(label.x);
    const py = pineLabelUsesBar(label) ? (pricePane ? barY(label.y) : 0) : y(label.y);
    if (!Number.isFinite(px) || !Number.isFinite(py)) continue;
    const path = new Path2D();
    hits.push({path, tooltip: label.tooltip ?? "", left, right, top, bottom});
    if (label.style !== undefined) {
      drawStyledPineLabel(ctx, path, label, px, py, left, right, top, bottom, pricePane);
      continue;
    }
    const custom = label.textalign != null ||
      label.text_font_family === "monospace" || Boolean(label.text_formatting);
    ctx.font = custom ? pineDrawingFont(8.25, label) : "11px system-ui";
    ctx.textAlign = custom ? label.textalign ?? "center" : "left";
    const lines = custom ? label.text.split("\n") : [label.text.replaceAll("\n", " ").slice(0, 160)];
    const lineHeight = custom ? 14 : 18, padding = custom ? 3 : 0;
    const height = lines.length * lineHeight + 2 * padding;
    const below = label.yloc === "belowbar";
    const reach = height + 5;
    const anchor = pineLabelAnchorY(label.yloc, py, pricePane, top, bottom, below ? 3 : reach, below ? reach : 3);
    ctx.fillStyle = "#3a6fd3";
    path.arc(px, anchor, 3, 0, 2 * Math.PI);
    ctx.fill(path);
    if (!label.text) continue;
    const width = Math.min(Math.max(...lines.map(line => ctx.measureText(line).width)) + 12, right - left);
    if (width <= 12) continue;
    const bx = Math.max(left, Math.min(right - width, px - width / 2));
    const by = Math.max(top, Math.min(bottom - height, anchor + (below ? 5 : -reach)));
    ctx.fillRect(bx, by, width, height);
    path.rect(bx, by, width, height);
    ctx.fillStyle = "#fff";
    paintPineLabelText(ctx, null, lines, bx + 6, by + padding, width - 12, lineHeight, top, bottom);
  }
  ctx.restore();
  return hits;
}

const PINE_LABEL_POINTS = {auto: 12, tiny: 7, small: 10, normal: 12, large: 18, huge: 24};

function pineDrawingFont(points, label) {
  const format = label.text_formatting ?? 0;
  const family = label.text_font_family === "monospace" ? "monospace" : "system-ui";
  return `${format & 2 ? "italic " : ""}${format & 1 ? "bold " : ""}${points}pt ${family}`;
}

function pineLabelInk(color) {
  return color && !(color.length === 9 && color.endsWith("00"));
}

function paintPineLabelText(ctx, path, lines, left, top, width, lineHeight, clipTop, clipBottom, outline=false) {
  const x = ctx.textAlign === "left" ? left : ctx.textAlign === "right" ? left + width : left + width / 2;
  const firstY = top + lineHeight / 2;
  const firstLine = Math.max(0, Math.floor((clipTop - firstY) / lineHeight));
  const endLine = Math.min(lines.length, 1 + Math.ceil((clipBottom - firstY) / lineHeight));
  for (let i = firstLine; i < endLine; i++) {
    const line = lines[i], y = firstY + i * lineHeight;
    if (outline) ctx.strokeText(line,x,y,width);
    ctx.fillText(line, x, y, width);
    if (path && line) {
      const m = ctx.measureText(line), scale = m.width > width ? width / m.width : 1;
      path.rect(x - m.actualBoundingBoxLeft * scale, y - m.actualBoundingBoxAscent,
        (m.actualBoundingBoxLeft + m.actualBoundingBoxRight) * scale,
        m.actualBoundingBoxAscent + m.actualBoundingBoxDescent);
    }
  }
}

function drawStyledPineLabel(ctx, path, label, px, py, left, right, top, bottom, pricePane) {
  const {text, color, textcolor, style, size, yloc} = label;
  const padding = 5, pointer = 6;
  const maxTextWidth = right - left - 2 * padding;
  if (maxTextWidth <= 0 || bottom <= top) return;
  const points = Math.min(64, typeof size === "number" ? size || PINE_LABEL_POINTS.auto : PINE_LABEL_POINTS[size]);
  const lineHeight = Math.ceil(points * 1.6);
  const lines = text.split("\n");
  ctx.font = pineDrawingFont(points, label);
  ctx.textAlign = label.textalign ?? "center";
  const width = Math.min(right - left, lines.reduce((max, line) => Math.max(max, ctx.measureText(line).width), 0) + 2 * padding);
  const height = lineHeight * lines.length + 2 * padding;
  if (["arrowdown","arrowup","circle","cross","diamond","flag","square","triangledown","triangleup","xcross"].includes(style)) {
    const radius=Math.max(2,points*.6), above=yloc==="abovebar";
    const anchor=pineLabelAnchorY(yloc,py,pricePane,top,bottom,
      radius*2+(above?height:0),radius*2+(above?0:height));
    if (pineLabelInk(color)) {
      ctx.save();ctx.fillStyle=ctx.strokeStyle=color;ctx.lineWidth=Math.max(1,radius*.25);
      drawSignalShape(ctx,style,px,anchor,radius);ctx.restore();
      path.rect(px-radius,anchor-radius,radius*2,radius*2);
    }
    if (text && pineLabelInk(textcolor)) {
      ctx.fillStyle=textcolor;
      paintPineLabelText(ctx,path,lines,px-width/2+padding,anchor+(above?-height-radius*2:radius*2)+padding,
                         width-2*padding,lineHeight,top,bottom);
    }
    return;
  }
  const up=style==="up"||style.startsWith("upper_"), down=style==="down"||style.startsWith("lower_");
  const roomAbove = up ? 0 : down ? height + pointer : height / 2;
  const roomBelow = down ? 0 : up ? height + pointer : height / 2;
  py = pineLabelAnchorY(yloc, py, pricePane, top, bottom, roomAbove, roomBelow);
  const bx = style.endsWith("left") ? px + pointer : style.endsWith("right") ? px - pointer - width : px - width / 2;
  const by = up ? py + pointer : down ? py - pointer - height : py - height / 2;
  const shoulderX = Math.min(pointer, width / 2), shoulderY = Math.min(pointer, height / 2);
  const cx = bx + (style.endsWith("_left") ? shoulderX : style.endsWith("_right") ? width-shoulderX : width/2);
  const cy = by + height / 2;
  const body = style !== "none" && style !== "text_outline" && pineLabelInk(color);
  if (body) {
    ctx.fillStyle = color;
    path.moveTo(bx, by);
    if (up) {
      path.lineTo(cx - shoulderX, by); path.lineTo(px, py); path.lineTo(cx + shoulderX, by);
    }
    path.lineTo(bx + width, by);
    if (style === "right") {
      path.lineTo(bx + width, cy - shoulderY); path.lineTo(px, py); path.lineTo(bx + width, cy + shoulderY);
    }
    path.lineTo(bx + width, by + height);
    if (down) {
      path.lineTo(cx + shoulderX, by + height); path.lineTo(px, py); path.lineTo(cx - shoulderX, by + height);
    }
    path.lineTo(bx, by + height);
    if (style === "left") {
      path.lineTo(bx, cy + shoulderY); path.lineTo(px, py); path.lineTo(bx, cy - shoulderY);
    }
    path.closePath();
    ctx.fill(path);
  }
  if (pineLabelInk(textcolor) && text) {
    ctx.fillStyle = textcolor;
    ctx.save();
    if (style==="text_outline" && pineLabelInk(color)) {
      ctx.lineWidth=Math.max(1,points*.18);ctx.strokeStyle=color;ctx.lineJoin="round";
    }
    paintPineLabelText(ctx, body ? null : path, lines, bx + padding, by + padding,
      width - 2 * padding, lineHeight, top, bottom,style==="text_outline" && pineLabelInk(color));
    ctx.restore();
  }
}

const pineLabelHovers = new WeakMap();

function bindPineLabelHover(canvas, tooltip, fallback = () => "") {
  const state = {tooltip, fallback, hits: [], pointer: null};
  pineLabelHovers.set(canvas, state);
  canvas.addEventListener("pointermove", event => {
    state.pointer = canvas.hasPointerCapture(event.pointerId) ? null : [event.clientX, event.clientY];
    refreshPineLabelHover(canvas, state);
  });
  for (const event of ["pointerleave", "gotpointercapture", "pointercancel"]) canvas.addEventListener(event, () => {
    state.pointer = null;
    refreshPineLabelHover(canvas, state);
  });
}

function publishPineLabelHits(canvas, hits) {
  const state = pineLabelHovers.get(canvas);
  if (!state) return;
  state.hits = hits;
  if (state.pointer) refreshPineLabelHover(canvas, state);
}

function refreshPineLabelHover(canvas, {tooltip, fallback, hits, pointer}) {
  let text = "";
  if (pointer) {
    const bounds = canvas.getBoundingClientRect(), x = pointer[0] - bounds.left, y = pointer[1] - bounds.top;
    if (x >= 0 && y >= 0 && x < bounds.width && y < bounds.height) {
      text = pineTableTooltip(canvas, pointer[0], pointer[1]);
      if (!text) {
        const ctx = canvas.getContext("2d"), scale = ctx.getTransform();
        const hit = hits.findLast(hit => x >= hit.left && x < hit.right && y >= hit.top && y < hit.bottom &&
          ctx.isPointInPath(hit.path, scale.a * x + scale.e, scale.d * y + scale.f));
        text = hit?.tooltip || fallback(x);
      }
    }
  }
  tooltip.textContent = text;
  tooltip.hidden = !text;
}

function drawingX(record, key) {
  return record.xloc === "bar_time" ? record["chart_" + key] : record[key];
}

function pineLineProjection(line, start, end, offset) {
  const first = drawingX(line, "x1"), second = drawingX(line, "x2");
  if (end <= start || ![first, line.y1, second, line.y2].every(Number.isFinite)) return null;
  let x1 = first - offset, x2 = second - offset, y1 = line.y1, y2 = line.y2;
  if (x2 < x1) [x1, y1, x2, y2] = [x2, y2, x1, y1];
  if (x1 === x2) {
    return x1 >= start && x1 < end && y1 !== y2 ? {left: x1, right: x2, y1, y2} : null;
  }
  const left = ["left", "both"].includes(line.extend) ? start : Math.max(start, x1);
  const right = ["right", "both"].includes(line.extend) ? end - 1 : Math.min(end - 1, x2);
  if (left > right) return null;
  function priceAt(x) {
    if (x === x1 || y1 === y2) return y1;
    if (x === x2) return y2;
    const t = (x - x1) / (x2 - x1);
    if (t < 0 || t > 1) {
      const scale = Math.max(Math.abs(y1), Math.abs(y2));
      const a = y1 / scale, b = y2 / scale;
      return (a + t * (b - a)) * scale;
    }
    return Math.sign(y1) === Math.sign(y2) ? y1 + t * (y2 - y1) : (1 - t) * y1 + t * y2;
  }
  return {left, right, priceAt};
}

function pineLineSegments(lines, start, end, offset) {
  return lines.map(line => pineLineSegment(pineLineProjection(line, start, end, offset))).filter(Boolean);
}

function pineLineSegment(projection) {
  if (!projection) return null;
  const {left, right, priceAt} = projection;
  const y1 = priceAt ? priceAt(left) : projection.y1;
  const y2 = priceAt ? priceAt(right) : projection.y2;
  return Number.isFinite(y1) && Number.isFinite(y2) ? [left, y1, right, y2] : null;
}

function pineLineStrokes(lines, start, end, offset, ordered = false) {
  const strokes = [];
  for (const line of lines) {
    const {color = "#2196F3FF", style = "solid", width = 1} = line;
    if (color === null || color.length === 9 && color.endsWith("00")) continue;
    const projection = pineLineProjection(line, start, end, offset);
    const segment = pineLineSegment(projection);
    if (!segment) continue;
    const arrows = [];
    if (style.startsWith("arrow_")) {
      let left = [drawingX(line, "x1") - offset, line.y1];
      let right = [drawingX(line, "x2") - offset, line.y2];
      if (left[0] > right[0]) [left, right] = [right, left];
      const visible = ([anchor]) => projection.left <= anchor && anchor <= projection.right;
      if ((style === "arrow_left" || style === "arrow_both") && visible(left)) arrows.push([left, right]);
      if ((style === "arrow_right" || style === "arrow_both") && visible(right)) arrows.push([right, left]);
    }
    strokes.push({color, style, width, segment, arrows, ...(ordered?{id:line.id}:{})});
  }
  return strokes;
}

function pineLineFillPolygons(fills, lines, start, end, offset, ordered = false) {
  if (!fills.length) return [];
  const projected = new Map(lines.map(line => [line.id, pineLineProjection(line, start, end, offset)]));
  const polygons = [];
  for (const fill of fills) {
    const a = projected.get(fill.line1), b = projected.get(fill.line2);
    if (fill.color == null || !a?.priceAt || !b?.priceAt) continue;
    const left = Math.max(a.left, b.left), right = Math.min(a.right, b.right);
    if (left >= right) continue;
    const al = a.priceAt(left), ar = a.priceAt(right), bl = b.priceAt(left), br = b.priceAt(right);
    if (![al, ar, bl, br].every(Number.isFinite) || al === bl && ar === br) continue;
    const polygon = points => ({color: fill.color, points, ...(ordered?{id:fill.id}:{})});
    if (al !== bl && ar !== br && (al < bl) !== (ar < br)) {
      // Split a crossing into two simple polygons. Normalize to keep differences finite.
      let dl = Math.abs(al - bl), dr = Math.abs(ar - br);
      if (!Number.isFinite(dl) || !Number.isFinite(dr)) {
        const scale = Math.max(Math.abs(al), Math.abs(ar), Math.abs(bl), Math.abs(br));
        dl = Math.abs(al / scale - bl / scale);
        dr = Math.abs(ar / scale - br / scale);
      }
      const length = Math.max(dl, dr);
      const fraction = (dl / length) / (dl / length + dr / length);
      const crossX = left + (right - left) * fraction;
      const crossY = a.priceAt(crossX);
      if (!Number.isFinite(crossY)) continue;
      const crossing = [crossX, crossY];
      polygons.push(polygon([[left, al], crossing, [left, bl]]), polygon([crossing, [right, ar], [right, br]]));
    } else {
      polygons.push(polygon([[left, al], [right, ar], [right, br], [left, bl]]));
    }
  }
  return polygons;
}

function drawPineLineFills(ctx, polygons, x, y) {
  if (!polygons.length) return;
  ctx.save();
  for (const {color, points} of polygons) {
    ctx.fillStyle = color;
    ctx.beginPath();
    const [[firstX, firstY], ...rest] = points;
    ctx.moveTo(x(firstX), y(firstY));
    for (const [px, py] of rest) ctx.lineTo(x(px), y(py));
    ctx.closePath();
    ctx.fill();
  }
  ctx.restore();
}

function drawPineLines(ctx, segments, x, y, color, width) {
  if (!segments.length) return;
  ctx.save();
  ctx.strokeStyle = color;
  ctx.lineWidth = width;
  ctx.beginPath();
  for (const [x1, y1, x2, y2] of segments) {
    ctx.moveTo(x(x1), y(y1));
    ctx.lineTo(x(x2), y(y2));
  }
  ctx.stroke();
  ctx.restore();
}

function drawPineLineStrokes(ctx, strokes, x, y) {
  if (!strokes.length) return;
  ctx.save();
  for (const {color, style, width, segment: [x1, y1, x2, y2], arrows} of strokes) {
    applyPineStroke(ctx, color, style, width);
    ctx.beginPath();
    ctx.moveTo(x(x1), y(y1));
    ctx.lineTo(x(x2), y(y2));
    appendPineArrows(ctx, arrows, x, y, width);
    ctx.stroke();
  }
  ctx.restore();
}

function appendPineArrows(ctx, arrows, x, y, width) {
  for (const [[tipX, tipY], [otherX, otherY]] of arrows) {
    const px = x(tipX), py = y(tipY);
    const dx = x(otherX) - px, dy = y(otherY) - py;
    const length = Math.hypot(dx, dy);
    if (!Number.isFinite(length) || length === 0) continue;
    const size = Math.min(Math.max(6, width * 3), 24, length);
    const alongX = size * (dx / length), alongY = size * (dy / length);
    ctx.moveTo(px + alongX - alongY / 2, py + alongY + alongX / 2);
    ctx.lineTo(px, py);
    ctx.lineTo(px + alongX + alongY / 2, py + alongY - alongX / 2);
  }
}

function applyPineStroke(ctx, color, style, width) {
  width=Math.min(width,2*Math.max(ctx.canvas?.width||1,ctx.canvas?.height||1,1024));
  ctx.strokeStyle = color;
  ctx.lineWidth = width;
  ctx.lineCap = style === "dotted" ? "round" : "butt";
  ctx.setLineDash(style === "dashed" ? [width * 4, width * 3] : style === "dotted" ? [1, width * 2] : []);
}

function clipPineRing(points, x, keep) {
  const result = [];
  let prior = points.at(-1);
  for (const point of points) {
    const inside = keep(point[0], x), priorInside = keep(prior[0], x);
    if (inside !== priorInside) {
      const t = (x - prior[0]) / (point[0] - prior[0]);
      const a = prior[1], b = point[1];
      result.push([x, Math.sign(a) === Math.sign(b) ? a + t * (b - a) : (1 - t) * a + t * b]);
    }
    if (inside) result.push(point);
    prior = point;
  }
  return result;
}

// Interpolate through each vertex before clipping. Open paths repeat their end points.
function pineCurve(points,closed) {
  const count=points.length;
  if (count<3 || points.some(pair=>!pair.every(Number.isFinite))) return points;
  const at=i=>points[closed?(i+count)%count:Math.min(count-1,Math.max(0,i))];
  const out=[];
  for(let i=0;i<count-(closed?0:1);i++) {
    const a=at(i-1),b=at(i),c=at(i+1),d=at(i+2);
    out.push(b);
    for(let k=1;k<12;k++) {
      const t=k/12,t2=t*t,t3=t2*t;
      const pair=b.map((value,j)=>(1-2.5*t2+1.5*t3)*value+(.5*t+2*t2-1.5*t3)*c[j]
                                  +(-.5*t+t2-.5*t3)*a[j]+(.5*t3-.5*t2)*d[j]);
      if(pair.every(Number.isFinite)) out.push(pair);
    }
  }
  if(!closed) out.push(points.at(-1));
  return out;
}

function pinePolylineGeometry(polylines, start, end, offset, ordered = false) {
  const fills = [], strokes = [];
  if (end <= start) return {fills, strokes};
  for (const row of polylines) {
    const vertices = row.xloc === "bar_time" ? row.chart_vertices : row.vertices;
    if (!vertices?.length) continue;
    const base = vertices.map(([x, y]) => [Number.isFinite(x) ? x - offset : null, y]);
    const points = row.curved ? pineCurve(base,row.closed) : base;
    if (row.closed && row.fill_color && points.every(([x, y]) => Number.isFinite(x) && Number.isFinite(y))) {
      const left = clipPineRing(points, start, (a, b) => a >= b);
      const clipped = clipPineRing(left, end - 1, (a, b) => a <= b);
      if (clipped.length >= 3) fills.push({points: clipped, color: row.fill_color, ...(ordered?{id:row.id}:{})});
    }
    if (row.line_color) {
      const edges = [];
      for (let i = 0; i < points.length - (row.closed ? 0 : 1); i++) {
        const [x1, y1] = points[i], [x2, y2] = points[(i + 1) % points.length];
        edges.push({x1, y1, x2, y2});
      }
      const segments = pineLineSegments(edges, start, end, 0);
      if (!segments.length) continue;
      const stroke = {segments, color: row.line_color, ...(ordered?{id:row.id}:{})};
      if (row.line_style !== undefined) {
        const arrows = [], style = row.line_style;
        if (!row.closed) {
          const add = (point, neighbor) => {
            if (point[0] !== null && neighbor[0] !== null && point[0] >= start && point[0] <= end - 1)
              arrows.push([point, neighbor]);
          };
          if (style === "arrow_left" || style === "arrow_both") add(points[0], points[1]);
          if (style === "arrow_right" || style === "arrow_both") add(points.at(-1), points.at(-2));
        }
        Object.assign(stroke, {style, width: row.line_width, arrows});
      }
      strokes.push(stroke);
    }
  }
  return {fills, strokes};
}

function drawPinePolylineStrokes(ctx, strokes, x, y) {
  for (const {segments, color, style, width, arrows} of strokes) {
    if (style === undefined) { drawPineLines(ctx, segments, x, y, color, 1); continue; }
    ctx.save();
    applyPineStroke(ctx, color, style, width);
    ctx.beginPath();
    for (const [x1, y1, x2, y2] of segments) {
      ctx.moveTo(x(x1), y(y1));
      ctx.lineTo(x(x2), y(y2));
    }
    appendPineArrows(ctx, arrows, x, y, width);
    ctx.stroke();
    ctx.restore();
  }
}

function* pinePolylinePrices({fills, strokes}) {
  for (const {points} of fills) for (const [, price] of points) yield price;
  for (const {segments} of strokes) for (const [, y1, , y2] of segments) {
    yield y1;
    yield y2;
  }
}

function pineBoxRects(boxes, start, end, offset, ordered = false) {
  const rects = [];
  if (end <= start) return rects;
  const visibleColor = color => color != null && !(color.length === 9 && color.endsWith("00"));
  for (const box of boxes) {
    const first = drawingX(box, "left"), second = drawingX(box, "right");
    if (![first, box.top, second, box.bottom].every(Number.isFinite)) continue;
    const left = Math.min(first, second) - offset, right = Math.max(first, second) - offset;
    const top = Math.max(box.top, box.bottom), bottom = Math.min(box.top, box.bottom);
    if (left === right && top === bottom) continue;
    const intersects = right >= start && left < end;
    const fill = intersects && visibleColor(box.bgcolor) ? box.bgcolor : null;
    const border = visibleColor(box.border_color) ? box.border_color : null;
    const extendLeft = left < right && (box.extend === "left" || box.extend === "both");
    const extendRight = left < right && (box.extend === "right" || box.extend === "both");
    const extended = extendLeft && right >= start || extendRight && left < end;
    const hasText = intersects && left < right && bottom < top && box.text && visibleColor(box.text_color);
    if (!hasText && fill === null && (border === null || !intersects && !extended)) continue;
    const bounds = intersects ? {
      left: Math.max(left, start), right: right >= end ? end - 1 : right,
      leftCut: left < start, rightCut: right >= end
    } : null;
    const rect = {bounds, top, bottom, fill, border, extendLeft, extendRight,
      width: box.border_width ?? 1, style: box.border_style ?? "solid", ...(ordered?{id:box.id}:{})};
    if (hasText) rect.text = {left, right, box};
    rects.push(rect);
  }
  return rects;
}

function drawPineBoxes(ctx, rects, x, y, paneLeft, paneRight) {
  if (!rects.length) return;
  ctx.save();
  for (const rect of rects) {
    const {bounds} = rect;
    const left = !bounds || bounds.leftCut ? paneLeft : x(bounds.left);
    const right = !bounds || bounds.rightCut ? paneRight : x(bounds.right);
    const top = y(rect.top), bottom = y(rect.bottom);
    if (rect.fill != null && right > left && bottom > top) {
      ctx.fillStyle = rect.fill;
      ctx.fillRect(left, top, right - left, bottom - top);
    }
    if (rect.border != null) {
      applyPineStroke(ctx, rect.border, rect.style, rect.width);
      const start = rect.extendLeft ? paneLeft : left, end = rect.extendRight ? paneRight : right;
      ctx.beginPath();
      if (end > start) {
        ctx.moveTo(start, top); ctx.lineTo(end, top);
        if (bottom > top) {ctx.moveTo(start, bottom); ctx.lineTo(end, bottom);}
      }
      if (bounds && bottom > top) {
        if (!bounds.leftCut) {ctx.moveTo(left, top); ctx.lineTo(left, bottom);}
        if (!bounds.rightCut && (right > left || bounds.leftCut)) {ctx.moveTo(right, top); ctx.lineTo(right, bottom);}
      }
      ctx.stroke();
    }
    if (rect.text) drawPineBoxText(ctx, rect.text.box, x(rect.text.left), x(rect.text.right), top, bottom);
  }
  ctx.restore();
}

const PINE_BOX_POINTS = {auto: 12, tiny: 8, small: 10, normal: 14, large: 20, huge: 36};
const pineBoxTextGraphemes = new Intl.Segmenter(undefined, {granularity: "grapheme"});

function wrapPineBoxText(ctx, text, width) {
  const lines = [];
  const fits = line => ctx.measureText(line).width <= width;
  for (const paragraph of text.split(/\r\n?|\n/)) {
    if (fits(paragraph)) {
      lines.push(paragraph);
      continue;
    }
    let line = "";
    for (const word of paragraph.match(/\S+/gu) ?? []) {
      const joined = line ? line + " " + word : word;
      if (fits(joined)) {
        line = joined;
        continue;
      }
      if (line) lines.push(line);
      if (fits(word)) {
        line = word;
        continue;
      }
      line = "";
      for (const {segment} of pineBoxTextGraphemes.segment(word)) {
        if (line && !fits(line + segment)) {
          lines.push(line);
          line = "";
        }
        line += segment;
      }
    }
    lines.push(line);
  }
  return lines;
}

function drawPineBoxText(ctx, box, left, right, top, bottom) {
  const width = right - left, height = bottom - top;
  if (width <= 0 || height <= 0) return;
  const size = box.text_size;
  const points = Math.min(64, (typeof size === "number" ? size : PINE_BOX_POINTS[size]) || PINE_BOX_POINTS.auto);
  const lineHeight = points * 1.6;
  const wrap = box.text_wrap === "auto";
  ctx.save();
  ctx.font = pineDrawingFont(points, box);
  ctx.textAlign = box.text_halign;
  ctx.textBaseline = "middle";
  ctx.fillStyle = box.text_color;
  const lines = wrap ? wrapPineBoxText(ctx, box.text, width) : [box.text.replace(/\r\n?|\n/g, " ")];
  const anchorX = box.text_halign === "left" ? left : box.text_halign === "right" ? right : left + width / 2;
  const freeHeight = Math.max(0, height - lines.length * lineHeight);
  const inset = box.text_valign === "top" ? 0 : box.text_valign === "bottom" ? freeHeight : freeHeight / 2;
  if (wrap) {
    ctx.beginPath();
    ctx.rect(left, top, width, height);
    ctx.clip();
  }
  for (let i = 0; i < lines.length && inset + i * lineHeight < height; i++) {
    ctx.fillText(lines[i], anchorX, top + inset + (i + .5) * lineHeight);
  }
  ctx.restore();
}

const PINE_TABLE_POINTS = {auto: 14, tiny: 8, small: 10, normal: 14, large: 20, huge: 36};

function pineTableTooltip(canvas, x, y) {
  const layer = canvas.parentElement?.querySelector(".pine-tables");
  if (!layer?.querySelector("[data-pine-tooltip]")) return "";
  const contains = node => {
    const {left, right, top, bottom} = node.getBoundingClientRect();
    return x >= left && x < right && y >= top && y < bottom;
  };
  if (!contains(layer)) return "";
  const table = Array.from(layer.children).findLast(contains);
  const cell = Array.from(table?.querySelectorAll("[data-pine-tooltip]") ?? []).find(contains);
  return cell?.dataset.pineTooltip ?? "";
}

function pineTableTracks(cells, indices, indexField, sizeField, unit) {
  const maximum = new Map();
  for (const cell of cells) {
    const index = cell[indexField];
    maximum.set(index, Math.max(maximum.get(index) ?? 0, cell[sizeField] ?? 0));
  }
  return indices.map(index => maximum.get(index) ? maximum.get(index) + unit : "max-content").join(" ");
}

function stylePineTableCell(td, cell) {
  td.style.textAlign = cell.text_halign;
  td.style.verticalAlign = cell.text_valign === "center" ? "middle" : cell.text_valign;
  if (cell.text_valign === "top") td.style.setProperty("--pine-cell-align", "flex-start");
  if (cell.text_valign === "bottom") td.style.setProperty("--pine-cell-align", "flex-end");
  const points = typeof cell.text_size === "number" ? cell.text_size || PINE_TABLE_POINTS.auto
    : PINE_TABLE_POINTS[cell.text_size];
  td.style.fontSize = `${Math.min(points, 4096)}pt`;
  if (cell.text_font_family === "monospace") td.style.fontFamily = "monospace";
  if (cell.text_formatting & 1) td.style.fontWeight = "bold";
  if (cell.text_formatting & 2) td.style.fontStyle = "italic";
  if (cell.tooltip) {
    td.dataset.pineTooltip = cell.tooltip;
    td.setAttribute("aria-description", cell.tooltip);
  }
}

function pineTableCells(record) {
  const key = (column, row) => row * record.columns + column;
  const ranges = new Map();
  for (const merge of record.merges ?? []) {
    for (let row = merge.start_row; row <= merge.end_row; row++) {
      for (let column = merge.start_column; column <= merge.end_column; column++) {
        ranges.set(key(column, row), merge);
      }
    }
  }
  const cells = new Map(), columns = new Set(), rows = new Set();
  for (const cell of record.cells) {
    const index = key(cell.column, cell.row);
    const merge = ranges.get(index);
    if (merge && (cell.column !== merge.start_column || cell.row !== merge.start_row)) continue;
    cells.set(index, cell);
    for (let column = cell.column; column <= (merge?.end_column ?? cell.column); column++) columns.add(column);
    for (let row = cell.row; row <= (merge?.end_row ?? cell.row); row++) rows.add(row);
  }
  return {key, ranges, cells, columns: [...columns].sort((a, b) => a - b), rows: [...rows].sort((a, b) => a - b)};
}

function renderPineTables(layer, tables) {
  if (!layer) return;
  const rendered = [];
  for (const record of tables) {
    const {key, ranges, cells, columns, rows} = pineTableCells(record);
    if (!cells.size) continue;
    const table = document.createElement("table");
    table.dataset.position = record.position;
    table.setAttribute("aria-label", "Таблица Pine");
    table.style.backgroundColor = record.bgcolor ?? "transparent";
    const styled = record.frame_width !== undefined;
    const grid = styled ? `${Math.min(record.border_width, 4096)}px solid ${record.border_color ?? "transparent"}` : null;
    if (styled) {
      table.style.borderCollapse = "separate";
      table.style.borderSpacing = "0";
      table.style.border = `${Math.min(record.frame_width, 4096)}px solid ${record.frame_color ?? "transparent"}`;
    }
    const neighbors = Array.from(cells.values()).filter(cell => !ranges.has(key(cell.column, cell.row)));
    if (ranges.size || neighbors.some(cell => cell.width > 0 || cell.height > 0)) {
      table.classList.add("pine-cell-layout");
      table.style.gridTemplateColumns = pineTableTracks(neighbors, columns, "column", "width", "cqw");
      table.style.gridTemplateRows = pineTableTracks(neighbors, rows, "row", "height", "cqh");
    }
    const body = table.createTBody();
    for (const [rowIndex, row] of rows.entries()) {
      const tr = body.insertRow();
      for (const [columnIndex, column] of columns.entries()) {
        const index = key(column, row);
        const cell = cells.get(index), merge = ranges.get(index);
        if (merge && !cell) continue;
        const td = tr.insertCell();
        if (styled) {
          if (rowIndex) td.style.borderTop = grid;
          if (columnIndex) td.style.borderLeft = grid;
        }
        if (ranges.size) {
          if (merge) {
            td.rowSpan = merge.end_row - row + 1;
            td.colSpan = merge.end_column - column + 1;
          }
          td.style.gridRow = `${rowIndex + 1} / span ${td.rowSpan}`;
          td.style.gridColumn = `${columnIndex + 1} / span ${td.colSpan}`;
        }
        if (!cell) continue;
        td.textContent = cell.text;
        td.style.color = cell.text_color ?? "transparent";
        td.style.backgroundColor = cell.bgcolor ?? "transparent";
        if (cell.width !== undefined) stylePineTableCell(td, cell);
      }
    }
    rendered.push(table);
  }
  layer.replaceChildren(...rendered);
  const canvas = layer.parentElement?.querySelector("canvas");
  const hover = pineLabelHovers.get(canvas);
  if (hover?.pointer) refreshPineLabelHover(canvas, hover);
}
