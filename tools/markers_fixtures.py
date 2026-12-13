"""Owned v1-v6 signal programs and manual finite expectations."""
import argparse
from tools.specification import ROOT
from packages.contracts.wire import canonical

def source(v,body):return f'//@version={v}\n'+('study' if v<5 else 'indicator')+'("Signals","",true)\n'+body+'\n'

def routing(v):
    setting='c=#12345680' if v<4 else 'c=input(#12345680,type=input.color)' if v==4 else 'c=input.color(#12345680)'
    legacy=',0' if v<=4 else ''
    size=',size=size.small' if v>=3 else ''
    return source(v,setting+'\ntc=close>20 ? #FFFFFFFF : #FFFF0080\nplot(close)\nbgcolor(close>20 ? c : na)\nbarcolor(close>20 ? c : na)\n'+
        f'plotshape(close>20,"Entry",shape.triangleup,location.belowbar,c{legacy},1,"BUY",tc{size})\n'+
        f'plotchar(close,"Price","*",location.absolute,c{legacy},-1,"",tc{size})')

def corpus_sources():return {f'signals-routing-v{v}.pine':routing(v).encode() for v in range(1,7)}

def corpus_cases(record):
    return [dict(id=f'signals-routing-v{v}',version=v,family='signals-routing',
        files={'source':record(f'examples/corpus/signals-routing-v{v}.pine'),'bars':record('conformance/visual-signals/bars.json')},inputs={},
        expected={'status':'compiled'},oracle={'reason':'Manual closes10/20/30/40; bool signal only bars2/3; colors and offsets do not rewrite source indices.',
            'outputs':[[10.,20.,30.,40.],[None]*4,[None]*4,[None,None,1.,1.],[10.,20.,30.,40.]]},execution={},
        history_replay={'equivalent':True,'reason':'Confirmed primary OHLC observations; no context visibility differences.'}) for v in range(1,7)]

def fixtures():
    cases=[];files={}
    def plot(values):return dict(title='',type='float',values=values)
    def signal(kind,values,color,*,title='',style=None,location='absolute',size='auto',offset=0,text='',char='',textcolor=None,typ='float'):
        return dict(title=title,type=typ,values=values,kind=kind,location=location,size=size,offset=offset,text=text,char=char,
            textcolors=textcolor or [None]*4,colors=color,linewidth=1,style=style or kind)
    def add(v,name,body,outputs=None,*,code=None,category='LANGUAGE_INVALID'):
        filename=f'v{v}-{name}.pine';files[filename]=source(v,body).encode()
        expected=dict(status='rejected',category=category,code=code) if code else dict(status='executed',title='Signals',shorttitle='',overlay=True,
            outputs=outputs,observation_count=4,qualifiers=['series']*len(outputs))
        cases.append(dict(case_id=f'v{v}-{name}',language_version=v,source=filename,bars='bars.json',expected=expected))
    for v in range(1,7):
        c=['#12345680']*4;tc=['#FFFF0080']*2+['#FFFFFFFF']*2;sz='small' if v>=3 else 'auto'
        add(v,'routing',routing(v).split('\n',2)[2].rstrip(),[plot([10.,20.,30.,40.]),
            signal('bgcolor',[None]*4,[None,None,*c[:2]]),signal('barcolor',[None]*4,[None,None,*c[:2]]),
            signal('plotshape',[None,None,1.,1.],c,title='Entry',style='triangleup',location='belowbar',size=sz,offset=1,text='BUY',textcolor=tc),
            signal('plotchar',[10.,20.,30.,40.],c,title='Price',location='absolute',size=sz,offset=-1,char='*',textcolor=tc)])
        add(v,'defaults','bgcolor(#123456)\nbarcolor(#123456)\nplotshape(close>20)\nplotchar(close>20)',[
            signal('bgcolor',[None]*4,['#1234561A' if v<6 else '#123456FF']*4),signal('barcolor',[None]*4,['#123456FF']*4),
            signal('plotshape',[None,None,1.,1.],['#2196F3FF']*4,style='xcross',location='abovebar',textcolor=['#2196F3FF']*4),
            signal('plotchar',[None,None,1.,1.],['#2196F3FF']*4,location='abovebar',char='★',textcolor=['#2196F3FF']*4)])
        legacy=',0' if v<=4 else ''
        add(v,'zero-absolute',f'plotshape(0,"",shape.circle,location.absolute,#12345680{legacy},0,"",#FFFFFF)',[
            signal('plotshape',[0.]*4,c,style='circle',location='absolute',textcolor=['#FFFFFFFF']*4)])
        add(v,'nested','if close>20\n    bgcolor(#123456)\nplot(close)',code='GLOBAL_ONLY_CALL')
        if v == 5:
            add(v,'dynamic-offset','barcolor(#123456,bar_index)',[signal('barcolor',[None]*4,['#123456FF']*4,offset=3)])
        else:
            add(v,'dynamic-offset','barcolor(#123456,bar_index)',code='ARGUMENT_QUALIFIER')
        if v<3:
            add(v,'bar-window-version','barcolor(#123456,show_last=1)',code='SIGNAL_WINDOW_VERSION')
        else:
            setting = '' if v==3 else 'n=input(2)\n'
            last = '2' if v==3 else 'n'
            force = ',force_overlay=true' if v>=5 else ''
            add(v,'color-windows',setting+f'barcolor(#12345680,offset=1,show_last={last})\n'
                f'bgcolor(#12345680,offset=-1,show_last=0{force})',
                [dict(signal('barcolor',[None]*4,c,offset=1),show_last=2),
                 dict(signal('bgcolor',[None]*4,c,offset=-1),show_last=0,**({'force_overlay':True} if force else {}))])
        if v==3:
            add(v,'bar-window-input','n=input(2)\nbarcolor(#123456,show_last=n)',code='ARGUMENT_QUALIFIER')
        if v < 3:
            add(v,'void-assignment','p=plotshape(close>20)\nplot(close)',[
                signal('plotshape',[None,None,1.,1.],['#2196F3FF']*4,style='xcross',location='abovebar',
                       textcolor=['#2196F3FF']*4), plot([10.,20.,30.,40.])])
        else:
            add(v,'void-assignment','p=plotshape(close>20)\nplot(close)',code='NESTED_EFFECT',category='PROFILE_UNCOVERED')
        if v>=3:
            add(v,'dynamic-text','plotshape(close>20,text=close>20 ? "A" : "B")',code='ARGUMENT_QUALIFIER')
            add(v,'input-size','s=input("small")\nplotshape(close>20,size=s)',code='ARGUMENT_QUALIFIER')
            add(v,'bad-shape','plotshape(close>20,style="unknown")',code='VISUAL_SIGNAL',category='RUNTIME_ERROR')
            add(v,'bad-offset','barcolor(#123456,offset=10001)',[signal('barcolor',[None]*4,['#123456FF']*4,offset=10001)])
        if v < 5:
            add(v, 'overlay-version', 'bgcolor(#123456, force_overlay=true)', code='VISUAL_OVERLAY_VERSION')
        else:
            add(v, 'overlay', 'bgcolor(#12345680, force_overlay=true)\nplotshape(close>20, force_overlay=true)\nplotchar(close>20, force_overlay=false)', [
                {**signal('bgcolor',[None]*4,c), 'force_overlay': True},
                {**signal('plotshape',[None,None,1.,1.],['#2196F3FF']*4,style='xcross',location='abovebar',textcolor=['#2196F3FF']*4), 'force_overlay': True},
                signal('plotchar',[None,None,1.,1.],['#2196F3FF']*4,location='abovebar',char='★',textcolor=['#2196F3FF']*4)])
            add(v, 'overlay-series', 'plotchar(close>20, force_overlay=close>20)', code='ARGUMENT_QUALIFIER')
        signed = [-10.,0.,10.,None]
        alpha = '80' if v<=4 else 'FF'
        arrow = dict(signal('plotarrow',signed,['#445566'+alpha,None,'#112233'+alpha,None],
                     title='Direction', location='relative', offset=-1),
                     minheight=7,maxheight=25,max_abs=10.)
        transp = ',50' if v<=4 else ''
        add(v,'arrow',f'plotarrow(close>35 ? na : close-20,"Direction",#112233,#445566{transp},-1,7,25)',[arrow])
        if v<4:
            add(v,'shape-display-version','plotshape(close>20,display=display.none)',code='VISUAL_DISPLAY_VERSION')
        else:
            force=',force_overlay=true' if v>=5 else ''
            pane={'force_overlay':True} if force else {}
            add(v,'signal-display',
                'plotshape(close>20,offset=1,show_last=1,display=display.none)\n'
                'plotchar(close,location=location.absolute,offset=-1,display=display.all)\n'
                f'plotarrow(close-20,offset=-1,show_last=2,display=display.none{force})',
                [dict(signal('plotshape',[None,None,1.,1.],['#2196F3FF']*4,style='xcross',
                             location='abovebar',textcolor=['#2196F3FF']*4,offset=1),show_last=1,display='none'),
                 dict(signal('plotchar',[10.,20.,30.,40.],['#2196F3FF']*4,char='★',
                             textcolor=['#2196F3FF']*4,offset=-1),display='all'),
                 dict(signal('plotarrow',[-10.,0.,10.,20.],['#F23645FF',None,'#00BCD4FF','#00BCD4FF'],
                             location='relative',offset=-1),minheight=5,maxheight=100,max_abs=20.,show_last=2,
                      display='none',**pane)])
        if v==4:
            add(v,'marker-destinations-version','plotchar(close,display=display.data_window)',code='VISUAL_DISPLAY_VERSION')
            add(v,'background-display-version','bgcolor(#12345680,display=display.none)',code='VISUAL_DISPLAY_VERSION')
            add(v,'barcolor-display-version','barcolor(#12345680,display=display.none)',code='VISUAL_DISPLAY_VERSION')
        if v>=5:
            base=['#2196F3FF']*4
            add(v,'marker-destinations',
                'show=input.bool(false)\n'
                'plotshape(close>20,"Boolean",location=location.absolute,offset=1,force_overlay=true,display=show ? display.none : display.pane + display.data_window)\n'
                'plotchar(close==30 ? na : bar_index-1,"Numeric",offset=-1,show_last=2,display=display.status_line + display.data_window)\n'
                'plotarrow(close>35 ? na : close-20,"Arrow",display=display.all - display.pane)',
                [dict(signal('plotshape',[False,False,True,True],base,title='Boolean',style='xcross',
                             textcolor=base,offset=1,typ='bool'),force_overlay=True,display=['pane','data_window']),
                 dict(signal('plotchar',[-1,0,None,2],base,title='Numeric',location='abovebar',char='★',
                             textcolor=base,offset=-1,typ='int'),show_last=2,display=['status_line','data_window']),
                 dict(signal('plotarrow',[-10.,0.,10.,None],['#F23645FF',None,'#00BCD4FF',None],
                             title='Arrow',location='relative'),minheight=5,maxheight=100,max_abs=10.,
                      display=['status_line','price_scale','data_window'])])
            add(v,'color-destinations','bgcolor(#12345680,display=display.pane + display.data_window)' if v==5
                else 'barcolor(#12345680,display=display.status_line)',code='VISUAL_DISPLAY_MODE',category='PROFILE_UNCOVERED')
            add(v,'color-display',
                'show=input.bool(false)\n'
                'bgcolor(#12345680,offset=-1,show_last=1,force_overlay=true,display=show ? display.all : display.none)\n'
                'barcolor(#12345680,offset=1,display=display.all)',
                [dict(signal('bgcolor',[None]*4,c,offset=-1),show_last=1,display='none',force_overlay=True),
                 dict(signal('barcolor',[None]*4,c,offset=1),display='all')])
        add(v,'arrow-bool','plotarrow(close>20)',code='ARGUMENT_TYPE')
        if v<3:
            add(v,'arrow-window-version','plotarrow(close,show_last=2)',code='SIGNAL_WINDOW_VERSION')
            add(v,'shape-window-version','plotshape(close>20,show_last=2)',code='SIGNAL_WINDOW_VERSION')
        else:
            force = ',force_overlay=true' if v>=5 else ''
            pane = {'force_overlay':True} if v>=5 else {}
            window_arrow = dict(signal('plotarrow',[-10.,0.,10.,20.],
                ['#F23645FF',None,'#00BCD4FF','#00BCD4FF'],location='relative',offset=-1),
                minheight=5,maxheight=100,max_abs=20.,show_last=2,**pane)
            window_shape = dict(signal('plotshape',[None,None,1.,1.],['#2196F3FF']*4,style='xcross',
                location='abovebar',textcolor=['#2196F3FF']*4,offset=1),show_last=1)
            window_char = dict(signal('plotchar',[10.,20.,30.,40.],['#2196F3FF']*4,char='★',
                textcolor=['#2196F3FF']*4,offset=-1),show_last=3,**pane)
            add(v,'signal-window',f'plotarrow(close-20,offset=-1,show_last=2{force})\n'
                'plotshape(close>20,offset=1,show_last=1)\n'
                f'plotchar(close,location=location.absolute,offset=-1,show_last=3{force})',
                [window_arrow,window_shape,window_char])
            add(v,'window-series','plotshape(close>20,show_last=bar_index)',code='ARGUMENT_QUALIFIER')
        color_source='plotarrow(close-20,colorup=close>35 ? #00FF00 : #0000FF)'
        if v==3:
            add(v,'arrow-series-color',color_source,code='ARGUMENT_QUALIFIER')
        if v>=4:
            add(v,'arrow-series-color',color_source,[dict(signal('plotarrow',[-10.,0.,10.,20.],
                ['#F23645FF',None,'#0000FFFF','#00FF00FF'],location='relative'),
                minheight=5,maxheight=100,max_abs=20.)])
        if v==6:
            add(v,'marker-destinations-series',
                'plotarrow(close,display=close>20 ? display.pane : display.data_window)',code='VISUAL_DISPLAY_VALUE')
            add(v,'arrow-heights','plotarrow(close,minheight=20,maxheight=10)',code='VISUAL_SIGNAL',category='RUNTIME_ERROR')
            add(v,'negative-window','plotchar(close,show_last=-1)',code='VISUAL_SIGNAL',category='RUNTIME_ERROR')
            add(v,'arrow-transp-unavailable','plotarrow(close,transp=50)',code='UNKNOWN_ARGUMENT')
        if v==6:add(v,'transp-unavailable','bgcolor(#123456,transp=50)',code='UNKNOWN_ARGUMENT')
        if v<3:add(v,'size-unavailable','plotshape(close>20,size=size.small)',code='UNDEFINED_VARIABLE')
    files['bars.json']=canonical(dict(schema_version='openpine.historical-bars.2',context_id='signals.test',symbol='TEST:SIGNALS',timeframe='1',
        bars=[dict(time=i*60000,open=c-1,high=c+2,low=c-2,close=c,volume=1.) for i,c in enumerate((10.,20.,30.,40.))]))+b'\n'
    files['cases.json']=canonical(dict(schema_version='openpine.conformance.cases.1',implementation_profile_id='openpine.historical-bars.1',
        oracle=dict(kind='independent_manual_expectations',basis='Manual OHLC and bool/zero/color/default expectations; no runtime-derived oracle.',external_pine_execution=False),
        rule_refs=[],assertion_refs=[],cases=cases))+b'\n'
    return files

def main(argv=None):
    p=argparse.ArgumentParser();p.add_argument('--check',action='store_true');a=p.parse_args(argv)
    files={'conformance/visual-signals/'+n:b for n,b in fixtures().items()};files.update({'examples/corpus/'+n:b for n,b in corpus_sources().items()})
    for name,raw in files.items():
        path=ROOT/name
        if a.check:assert path.read_bytes()==raw,name
        else:path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(raw)
    print('Visual signal fixtures verified.')
if __name__=='__main__':main()
