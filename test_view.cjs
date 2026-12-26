// SPDX-License-Identifier: GPL-2.0-only
const fs = require('node:fs'), path=require('node:path'), assert=require('node:assert/strict');
const test = require('node:test');
const profiles = require('./profiles.json');
const js = fs.readFileSync(path.join(__dirname,'sr7420.js'),'utf8');
const target={model:'ZTE ZXSLC SR7420',kernel:'6.18.60'};
function harness({b=target,profile=profiles.sr7420,missing=false,policy='sqm',oc='off'}={}) {
    const log=[];
    const rpc={declare:({object,method})=>async (...args)=>{
        const op=object+'.'+method;
        log.push([op,...args]);
        if (op==='system.board') return b;
        if (missing) throw Error('denied');
        if (op==='system.info') return {memory:{total:883428*1024,available:504192*1024}};
        if (op==='network.device.status') return {carrier:true,speed:2500};
        if (op==='network.wireless.status') return profile.radios;
        if (op==='uci.get') {
            if(args[0]==='network') return {value:profile.wan};
            if(args[0]==='firewall') return {values:{cfg:{flow_offloading:'1',flow_offloading_hw:'0'}}};
            if(args[0]==='openclash') return {value:args[2]==='enable'?(oc==='off'?'0':'1'):oc};
            return {values:{cfg:{enabled:policy===args[0]?'1':'0'}}};
        }
        throw Error(op);
    }};
    const E=(tag,attrs,children)=>({tag,attrs,children});
    const view=Function('rpc','view','E','document',js)(rpc,{extend:x=>x},E,{createTextNode:x=>x});
    return {log,run:async()=>view.render(await view.load()).children[2].children[0].children.map(tr=>tr.children.map(td=>td.children[0]))};
}
test('SR7420 default ports, open Wi-Fi and memory',async()=>{
    const h=harness(), rows=await h.run();
    assert.match(JSON.stringify(rows),/862.7 MiB/);
    assert.equal(rows.filter(x=>x[2].includes('开放 AP')).length,2);
    assert.ok(rows.some(x=>x[0]==='5 GHz · radio1' && x[2].includes('路径匹配')));
    assert.deepEqual(h.log.filter(x=>x[0]==='network.device.status').map(x=>x[1]),['lan1','lan2','lan3','lan4']);
    assert.ok(h.log.every(x=>['network.device.status','network.wireless.status','system.info','system.board','uci.get'].includes(x[0])));
});
test('SR7410 board stops before collecting data',async()=>{
    const h=harness({b:{model:'ZTE SR7410'}});
    assert.match(JSON.stringify(await h.run()),/已停止/);
    assert.equal(h.log.length,1);
});
test('reversed UCI names follow band and PCIe, eth0 flagged',async()=>{
    const rows=await harness({profile:profiles.sr7410}).run();
    assert.ok(rows.some(x=>x[0]==='5 GHz · radio0' && x[2].includes('路径匹配')));
    assert.ok(rows.some(x=>x[1]==='eth0' && x[2].includes('请检查')));
});
test('missing read privileges',async()=>{
    const rows=JSON.stringify(await harness({missing:true}).run());
    assert.match(rows,/未能读取/); assert.match(rows,/未按 radio/);
    assert.doesNotMatch(rows,/已连接/);
});
test('SQM and TUN hints, no non-TUN false positive for redir-host',async()=>{
    for (const [policy,oc,warn] of [['sqm','off',true],['qos','off',true],['','fake-ip-tun',true],['','redir-host',false]]) {
        const rows=await harness({policy,oc}).run();
        assert.equal(rows.find(x=>x[0]==='转发策略')[2].includes('请检查'),warn);
    }
});
test('unknown path and duplicate band, no sensitive output',async()=>{
    const profile=structuredClone(profiles.sr7420);
    profile.radios.radio0.config.path='unknown';
    profile.radios.radio0.interfaces[0].config.key='NEVER_DISPLAY';
    profile.radios.extra=profile.radios.radio1;
    const rows=JSON.stringify(await harness({profile}).run());
    assert.match(rows,/路径待核对/); assert.match(rows,/无法唯一/); assert.doesNotMatch(rows,/NEVER_DISPLAY/);
});
