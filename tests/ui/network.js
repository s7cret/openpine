"use strict";
document.getElementById('run-network-checks').onclick=async()=>{
 const savedFetch=window.fetch,results=[],busy={diagnostics:[{code:'COORDINATOR_BUSY',message:'busy'}],admission:{retryable:true}};
 const reply=(status,value,after='0')=>new Response(JSON.stringify(value),{status,headers:{'Content-Type':'application/json','Retry-After':after}});
 const expect=(value,message)=>{if(!value)throw new Error(message);};
 const until=async(predicate)=>{for(let i=0;i<100;i++){if(predicate())return;await new Promise(r=>setTimeout(r,5));}throw new Error('UI state not reached');};
 const check=async(name,action)=>{try{await action();results.push({name,passed:true});}catch(error){results.push({name,passed:false,message:error.message});}};
 try{
  await check('busy GET retries and shows resource waiting',async()=>{let calls=0,visible=false;window.fetch=async()=>{calls++;if(calls>1)visible ||= !document.getElementById('api-wait').hidden&&document.getElementById('api-wait-text').textContent.includes('Ожидание ресурсов');return calls<3?reply(503,busy):reply(200,{ok:true});};expect((await api('/api/test')).ok&&calls===3&&visible,'read retry or waiting UI missing');});
  await check('unkeyed POST is never replayed',async()=>{let calls=0;window.fetch=async()=>{calls++;return reply(503,busy);};try{await api('/api/compile',{});}catch(error){expect(error.status===503,'wrong error');}expect(calls===1,'mutation was replayed');});
  await check('storage error remains final',async()=>{let calls=0;window.fetch=async()=>{calls++;return reply(503,{diagnostics:[{code:'STORAGE_UNAVAILABLE',message:'disk unavailable'}]});};try{await api('/api/test');}catch(error){expect(error.message==='disk unavailable','storage error hidden');}expect(calls===1,'storage failure retried');});
  await check('keyed creation preserves body and key after lost response',async()=>{const calls=[];window.fetch=async(path,options)=>{calls.push({path,body:options.body,key:options.headers['X-OpenPine-Request']});if(calls.length===1)throw new TypeError('lost');return reply(201,{ok:true});};await api('/api/experiments',{name:'one'},{requestId:'a'.repeat(32)});expect(calls.length===2&&JSON.stringify(calls[0])===JSON.stringify(calls[1]),'changed identity on retry');});
  await check('waiting can be cancelled without replaying a mutation',async()=>{window.fetch=async()=>reply(503,busy,'1');const task=api('/api/test').then(()=>false,()=>true);await until(()=>!document.getElementById('api-wait').hidden);document.getElementById('api-wait-cancel').click();expect(await task,'cancel did not end wait');expect(document.getElementById('api-wait').hidden,'stale waiting panel');});
  await check('retry count is bounded at eight',async()=>{let calls=0;window.fetch=async()=>{calls++;return reply(503,busy);};try{await api('/api/test');}catch(error){}expect(calls===8,'retry budget violated');});
  await check('pending creation survives interrupted response and restores identity',async()=>{window.fetch=async()=>{throw new TypeError('lost');};const task=createResearch('experiment',{name:'recover'}).then(()=>false,()=>true);await until(()=>!document.getElementById('api-wait').hidden);document.getElementById('api-wait-cancel').click();expect(await task,'request did not stop');const saved=pendingRead('experiment');expect(saved&&saved.payload.name==='recover','pending request lost');const id='b'.repeat(32);window.fetch=async()=>reply(200,{resource_id:id,experiment_id:id,request_id:saved.request_id});await restoreResearchOperations();expect(!pendingRead('experiment')&&selectedExperiment===id,'restored another identity');expect(document.getElementById('qa-selection').textContent===id,'restored identity not visible');});
  await check('changed parameters cannot overwrite a pending request',async()=>{const value={schema_version:'openpine.pending-research.1',kind:'search',origin:location.origin,request_id:'c'.repeat(32),payload:{name:'original'}};localStorage.setItem(pendingKey('search'),JSON.stringify(value));let calls=0;window.fetch=async()=>{calls++;return reply(200,{});};let rejected=false;try{await createResearch('search',{name:'changed'});}catch(error){rejected=true;}expect(rejected&&calls===0&&pendingRead('search').payload.name==='original','pending intent overwritten');localStorage.removeItem(pendingKey('search'));});
  await check('definitive invalid request can be corrected after negative receipt lookup',async()=>{window.fetch=async(path)=>path.startsWith('/api/operations/')?reply(404,{diagnostics:[{code:'OPERATION_NOT_FOUND',message:'not found'}]}):reply(400,{diagnostics:[{code:'REQUEST_INVALID',message:'bad input'}]});let rejected=false;try{await createResearch('search',{name:'invalid'});}catch(error){rejected=error.status===400;}expect(rejected&&!pendingRead('search'),'rejected intent blocks correction');});
  await check('pre-dispatch rejection is safe even for an unkeyed write',async()=>{
    let calls=0;
    window.fetch=async()=>++calls===1?reply(503,{...busy,admission:{not_started:true,reason:'slot_limit'}}):reply(200,{ok:true});
    expect((await api('/api/compile',{})).ok&&calls===2,'pre-dispatch rejection was lost');
    expect(opNetwork.history().some(e=>e.admission?.reason==='slot_limit'),'missing admission log');
    calls=0;
    window.fetch=async()=>{calls++;throw new TypeError('connection lost');};
    await api('/api/compile',{}).then(()=>{throw Error('missing failure');},()=>{});
    expect(calls===1,'unconfirmed write repeated');
  });
  await check('parallel reads coalesce and queued priority survives cancellation',async()=>{
    const calls=[],release={};
    window.fetch=path=>new Promise(resolve=>{calls.push(path);release[path]=()=>resolve(reply(200,{path}));});
    const first=api('/a'),copy=api('/a'),second=api('/b'),low=api('/low',undefined,{priority:'prefetch'});
    const chart=api('/chart'),stop=api('/x/cancel',{});
    const signal=new AbortController();
    const stale=api('/discard',undefined,{signal:signal.signal}).catch(e=>e.cancelled);
    signal.abort();
    await until(()=>calls.length===3);
    expect(calls.join(',')==='/a,/b,/x/cancel','duplicate read or control queued behind data');
    release['/a']();
    await until(()=>calls.length===4);
    expect(calls[3]==='/chart'&&await stale,'priority or cancellation');
    release['/chart']();
    await until(()=>calls.length===5);
    for(const url of ['/b','/x/cancel','/low'])release[url]();
    await Promise.all([first,copy,second,low,chart,stop]);
    expect(opNetwork.state().length===0,'leaked permits');
  });
  await check('post-write refresh cannot join a stale read',async()=>{
    let release,version=0;
    window.fetch=async(path,options)=>{
      if(options.method==='POST')return reply(200,{version:++version});
      if(!version)return new Promise(resolve=>{release=()=>resolve(reply(200,{version:0}));});
      return reply(200,{version});
    };
    const stale=api('/before');
    await api('/write',{});
    const fresh=await api('/before');
    release();
    expect(fresh.version===1&&(await stale).version===0,'stale read reused after mutation');
  });
  await check('writes execute sequentially and waiting is bounded',async()=>{
    const release=[];
    window.fetch=()=>new Promise(resolve=>release.push(()=>resolve(reply(200,{ok:true}))));
    const jobs=Array.from({length:32},(_,i)=>api('/api/compile',{i}));
    await until(()=>release.length===1);
    expect(await api('/overload',{}).then(()=>false,e=>e.message.includes('Очередь')),'no queue limit');
    for(let i=0;i<jobs.length;i++){
      await until(()=>release.length>i);
      expect(release.length===i+1,'parallel writes');
      release[i]();
    }
    await Promise.all(jobs);
    expect(opNetwork.state().length===0,'uncleared queue');
  });
 }finally{window.fetch=savedFetch;for(const kind of Object.keys(researchOperationCollections)){localStorage.removeItem(pendingKey(kind));localStorage.removeItem('openpine.research-selection.'+kind);}renderPendingResearch();}
 document.getElementById('network-results').textContent=JSON.stringify({schema_version:'openpine.network-ui.1',status:results.every(r=>r.passed)?'passed':'failed',cases:results},null,2);
};
