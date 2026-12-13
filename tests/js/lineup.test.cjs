const test = require("node:test");
const assert = require("node:assert/strict");
const vm = require("node:vm");
const fs = require("node:fs");
const path = require("node:path");
const source = fs.readFileSync(path.join(__dirname, "../../application/static/lineup.js"), "utf8");

function setup(sizes=[2,6,6,4]) {
    const initial=[1,4,4,2];
    let id=0;
    const groups=["GK","DEF","MID","ATT"].map((position,i)=>{
        const rows=Array.from({length:sizes[i]},(_,n)=>{
            const starter={checked:n<initial[i]},reserve={checked:n>=initial[i]};
            return {dataset:{player:String(++id),attack:String(90-n),middle:"60",defence:"50"},starter,reserve,
                querySelector:s=>s.includes("starter")?starter:reserve};
        });
        const g={rows,dataset:{position,required:String(initial[i])},counter:{},invalid:false,
            querySelectorAll:s=>s==="[data-player]"?rows:rows.filter(r=>r.starter.checked),
            querySelector:()=>g.counter,classList:{toggle:(_,v)=>{g.invalid=v;}}};
        return g;
    });
    const rows=groups.flatMap(g=>g.rows);
    const options={"4-4-2":[1,4,4,2],"4-3-3":[1,4,3,3],"4-5-1":[1,4,5,1],"5-3-2":[1,5,3,2]};
    const select=(value,data)=>({value,handlers:{},get selectedOptions(){return [{dataset:data(this.value)}];},
        addEventListener(name,fn){this.handlers[name]=fn;},change(value){this.value=value;this.handlers.change();}});
    const formation=select("4-4-2",v=>({requirements:JSON.stringify(Object.fromEntries(groups.map((g,i)=>[g.dataset.position,options[v][i]])))}));
    const tactic=select("balanced",v=>({note:v+" note"}));
    const hiddenFormation={},hiddenTactic={},buttons=[{},{}];
    rows.filter(r=>r.reserve.checked).slice(7).forEach(r=>r.reserve.checked=false);
    const form={dataset:{benchTarget:String(Math.min(7,Math.max(0,rows.length-11)))},
        querySelectorAll(s){
            if(s==="[data-required]")return groups;
            if(s==="[data-player]")return rows;
            if(s.includes("starter")&&s.includes(":checked"))return rows.filter(r=>r.starter.checked);
            if(s.includes("reserve")&&s.includes(":checked"))return rows.filter(r=>r.reserve.checked);
            if(s==='button[type="submit"]')return buttons;
            throw new Error(s);
        },querySelector:s=>s.includes("formation")?hiddenFormation:hiddenTactic,addEventListener(){}};
    const elements={"lineup-selection":form,formation,tactic,
        "auto-select-lineup":{href:"https://example.test/lineup.html?formation=4-4-2&tactic=balanced&auto=1"},
        "apply-lineup-settings":{},"tactic-note":{},"lineup-count":{},"lineup-warning":{}};
    const home={},bar={style:{}};
    const scouting={dataset:{scouting:"attack",awayRating:"60"},querySelector:s=>s.includes("home")?home:bar};
    vm.runInNewContext(source,{URL,document:{getElementById:id=>elements[id],querySelectorAll:()=>[scouting]}});
    return {groups,rows,formation,tactic,elements,buttons,hiddenFormation,hiddenTactic,home};
}

for(const size of [18,20]) test("formation automatically rebalances an "+size+" player squad",()=>{
    const s=setup(size===18?[2,6,6,4]:[2,7,6,5]);
    const {groups,rows,formation,tactic,buttons,elements}=s;
    // Keep an intentionally selected lower-rated midfielder.
    groups[2].rows[0].starter.checked=false;groups[2].rows[0].reserve.checked=true;
    groups[2].rows[5].starter.checked=true;groups[2].rows[5].reserve.checked=false;
    formation.change("4-5-1");
    assert.equal(groups[2].counter.textContent,"5/5 starters");
    assert.equal(groups[3].counter.textContent,"1/1 starters");
    assert.equal(groups[2].rows[5].starter.checked,true);
    assert.equal(groups[3].rows[0].starter.checked,true);
    assert.equal(groups[3].rows[1].reserve.checked,true);
    for(const shape of ["4-3-3","5-3-2","4-4-2","4-5-1"]){
        formation.change(shape);
        assert.equal(rows.filter(r=>r.starter.checked).length,11);
        assert.equal(rows.filter(r=>r.reserve.checked).length,7);
        assert.ok(rows.every(r=>!(r.starter.checked&&r.reserve.checked)));
        assert.ok(groups.every(g=>!g.invalid));
        assert.equal(buttons[0].disabled,false);
        assert.equal(s.hiddenFormation.value,shape);
        assert.equal(elements["lineup-warning"].hidden,true);
        assert.equal(s.home.textContent,Math.round(rows.filter(r=>r.starter.checked).reduce((sum,r)=>sum+Number(r.dataset.attack),0)/11));
    }
    const before=rows.map(r=>r.starter.checked);
    tactic.change("high_press");
    assert.deepEqual(rows.map(r=>r.starter.checked),before);
    assert.equal(s.hiddenTactic.value,"high_press");
    assert.equal(new URL(elements["auto-select-lineup"].href).searchParams.get("formation"),"4-5-1");
});
test("insufficient positional depth remains invalid",()=>{
    const s=setup([2,6,4,6]);
    s.formation.change("4-5-1");
    assert.equal(s.groups[2].counter.textContent,"4/5 starters");
    assert.equal(s.buttons[0].disabled,true);
    assert.equal(s.elements["lineup-warning"].hidden,false);
});
