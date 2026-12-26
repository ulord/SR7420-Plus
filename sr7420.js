// SPDX-License-Identifier: GPL-2.0-only
'use strict';
'require view';
'require rpc';

const board = rpc.declare({object:'system', method:'board'});
const info = rpc.declare({object:'system', method:'info'});
const device = rpc.declare({object:'network.device', method:'status', params:['name']});
const radio = rpc.declare({object:'network.wireless', method:'status'});
const config = rpc.declare({object:'uci', method:'get', params:['config','type']});
const option = rpc.declare({object:'uci', method:'get', params:['config','section','option']});
const ports = ['lan1','lan2','lan3','lan4'];
const rules = ['sqm','qos','eqos','mwan3'];
const yes = x => [1,true,'1','on','true','yes'].includes(x);
const flag = x => yes(x) ? '开' : [0,false,'0','off','false','no'].includes(x) ? '关' : '未知';
const read = p => p.catch(() => null);
const get = (c,s,k) => read(option(c,s,k)).then(x => x && x.value);
const sections = (c,t) => read(config(c,t)).then(x => x && x.values ? Object.values(x.values) : null);
const isTarget = b => !!b && (/^(ZTE\s+)?(ZXSLC\s+)?SR7420$/i.test(b.model || '') ||
    /^zte[, _-](?:zx279133-)?sr7420$/i.test(b.board_name || ''));

async function collect() {
    const b = await read(board());
    if (!isTarget(b)) return {b};
    const [sys,links,radios,wan,fw,policies,oc,mode] = await Promise.all([
        read(info()), Promise.all(ports.map(n => read(device(n)))), read(radio()),
        get('network','wan','device'), sections('firewall','defaults'),
        Promise.all(rules.map(k => sections(k,undefined).then(a =>
            a && a.some(s => yes(s.enable) || yes(s.enabled))))),
        get('openclash','config','enable'), get('openclash','config','en_mode')
    ]);
    return {b,sys,links,radios,wan,fw,policies,oc,mode};
}

function inspect(d) {
    const rows = [];
    const add = (key,value,note,warning=false) => rows.push([key,value,note,warning]);
    if (!isTarget(d.b)) {
        add('机型核对','未确认 SR7420','已停止。请核对设备树型号和读取权限。',true);
        return rows;
    }
    const mem = d.sys && d.sys.memory || {};
    const mib = n => Number.isFinite(n) ? (n/1048576).toFixed(1)+' MiB' : '未知';
    add('系统',d.b.model || d.b.board_name,'内核 '+(d.b.kernel || '未知'));
    add('可用 / 总内存',mib(mem.available)+' / '+mib(mem.total),'内存总量无法单独证明方案 3 已生效。');
    add('WAN 配置',d.wan || '未知', d.wan === 'lan4' ? '符合 USB44 默认映射。' :
        '默认使用 lan4。若自定义了 VLAN 或端口，请按实际拓扑核对。', d.wan !== 'lan4');
    ports.forEach((name,i) => {
        const p = d.links[i] || {};
        const up = p.carrier;
        const label = up === true ? '已连接' : up === false ? '未连接' : '未知';
        const speed = up && Number(p.speed)>0 ? ' · '+Number(p.speed)+' Mbps' : '';
        add(name,label+speed,name===d.wan ? '当前 WAN 设备' : '物理链路状态，不代表已联网。');
    });
    const entries = Object.entries(d.radios || {});
    for (const [band,addr,title] of [['2g','0001:01:00.0','2.4 GHz'],['5g','0000:01:00.0','5 GHz']]) {
        const matches = entries.filter(([,v]) => (v.config||{}).band===band);
        if (matches.length!==1) {
            add(title,'待核对','无法唯一识别频段，未按 radio 编号猜测。',true);
            continue;
        }
        const [key,r] = matches[0], c = r.config || {};
        const mapped = String(c.path || '').split('/').pop()===addr;
        const aps = (r.interfaces||[]).filter(v=>v.config && v.config.mode==='ap' && !yes(v.config.disabled));
        const open = aps.some(v=>v.config.encryption==='none');
        const state = r.up===true ? '无线已启动' : r.up===false ? '未启动' : '状态未知';
        let note = mapped ? 'PCIe 路径匹配' : 'PCIe 路径待核对';
        if (open) note += ' · 检出开放 AP 配置，请设置加密';
        if (!aps.length || aps.some(v=>!v.config.encryption)) note += ' · AP 加密信息不完整';
        add(title+' · '+key,state+' · '+(c.htmode || '带宽未知'),note,!mapped||open||r.up!==true);
    }
    const f = (d.fw||[])[0] || {};
    const active = yes(f.flow_offloading)||yes(f.flow_offloading_hw);
    add('防火墙流量卸载','软件 '+flag(f.flow_offloading)+' / 硬件 '+flag(f.flow_offloading_hw),
        '仅读取 UCI 开关。WOE 收发与 NPU 实际命中需另查驱动计数。');
    const checks = rules.filter((k,i)=>d.policies[i]===true);
    if (yes(d.oc) && /tun/i.test(d.mode||'')) checks.push('OpenClash TUN');
    const missing = rules.filter((k,i)=>d.policies[i]==null);
    if (d.oc==null || (yes(d.oc) && !d.mode)) missing.push('OpenClash');
    add('转发策略',checks.join('、') || '未检出目标策略',
        checks.length && active ? '流量卸载同时开启，建议对照测试限速和分流是否生效。' :
        '按启用标志初筛，未验证实际转发路径。',!!checks.length && active);
    if (missing.length) add('未能读取',missing.join('、'),'可能未安装、未配置或当前账号无读取权限。');
    return rows;
}

return view.extend({
    load: collect,
    render: function(data) {
        const rows = inspect(data);
        const cell = (s,style) => E('td',{style:'padding:10px;overflow-wrap:anywhere;'+style},
            [document.createTextNode(String(s))]);
        return E('div',{},[
            E('h2',{},'SR7420 体检'),
            E('p',{},'只读快照 · 刷新页面更新数据 · 不自动修改网络'),
            E('table',{'class':'table'},[
                E('tbody',{},rows.map(([k,v,n,w]) => E('tr',{},[
                    cell(k,'font-weight:600'),cell(v,'font-weight:600'),
                    cell((w?'请检查 · ':'')+n,w?'border-left:3px solid #d97706':'')
                ])))
            ])
        ]);
    },
    handleSaveApply:null, handleSave:null, handleReset:null
});
