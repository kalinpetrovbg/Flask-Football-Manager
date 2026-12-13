// Execute the actual browser script with minimal DOM doubles.
const test = require("node:test");
const assert = require("node:assert/strict");
const vm = require("node:vm");
const fs = require("node:fs");
const path = require("node:path");
const source = fs.readFileSync(path.join(__dirname, "../../application/static/lineup.js"), "utf8");

test("changing formation and tactic immediately updates counts and submitted settings", () => {
    const groups = ["GK","DEF","MID","ATT"].map((position,i) => {
        const g = {
            dataset: {position, required: String([1,4,4,2][i])},
            selected: [1,4,4,2][i], counter: {}, invalid: false,
            querySelectorAll: () => Array(g.selected).fill({}),
            querySelector: () => g.counter,
            classList: {toggle: (_,v) => {g.invalid=v;}},
        };
        return g;
    });
    const options = {"4-4-2":[1,4,4,2],"4-3-3":[1,4,3,3],"4-5-1":[1,4,5,1],"5-3-2":[1,5,3,2]};
    const select = (value, data) => ({
        value, handlers:{},
        get selectedOptions(){return [{dataset:data(this.value)}];},
        addEventListener(name,fn){this.handlers[name]=fn;},
        change(value){this.value=value;this.handlers.change();}
    });
    const formation=select("4-4-2",v=>({requirements:JSON.stringify(Object.fromEntries(groups.map((g,i)=>[g.dataset.position,options[v][i]])))}));
    const tactic=select("balanced",v=>({note:v+" note"}));
    const hiddenFormation={},hiddenTactic={},buttons=[{},{}];
    const form={
        dataset:{benchTarget:"7"},
        querySelectorAll(s){
            if(s==="[data-required]")return groups;
            if(s.includes("starter")&&s.includes(":checked"))return Array(groups.reduce((sum,g)=>sum+g.selected,0)).fill({});
            if(s.includes("reserve")&&s.includes(":checked"))return Array(7).fill({});
            if(s==='button[type="submit"]')return buttons;
            throw new Error(s);
        },
        querySelector(s){return s.includes("formation")?hiddenFormation:hiddenTactic;},
        addEventListener(){}
    };
    const elements={
        "lineup-selection":form,formation,tactic,
        "auto-select-lineup":{href:"https://example.test/lineup.html?formation=4-4-2&tactic=balanced&auto=1"},
        "apply-lineup-settings":{},"tactic-note":{},"lineup-count":{},"lineup-warning":{}
    };
    vm.runInNewContext(source,{URL,document:{getElementById:id=>elements[id]}});
    assert.equal(buttons[0].disabled,false);
    assert.equal(elements["apply-lineup-settings"].hidden,true);
    formation.change("4-3-3");
    assert.equal(groups[2].counter.textContent,"4/3 starters");
    assert.equal(groups[3].counter.textContent,"2/3 starters");
    assert.equal(groups[2].invalid,true);
    assert.equal(groups[3].invalid,true);
    assert.equal(buttons[0].disabled,true);
    assert.equal(hiddenFormation.value,"4-3-3");
    assert.equal(groups[2].selected,4); // no silent deselection
    groups[2].selected=3;groups[3].selected=3;
    tactic.change("high_press");
    assert.equal(buttons[1].disabled,false);
    assert.equal(elements["lineup-warning"].hidden,true);
    assert.equal(hiddenTactic.value,"high_press");
    assert.equal(elements["tactic-note"].textContent,"high_press note");
    const url=new URL(elements["auto-select-lineup"].href);
    assert.equal(url.searchParams.get("formation"),"4-3-3");
    assert.equal(url.searchParams.get("tactic"),"high_press");
    assert.equal(url.searchParams.get("auto"),"1");
    formation.change("5-3-2");
    assert.equal(groups[1].counter.textContent,"4/5 starters");
    assert.equal(groups[3].counter.textContent,"3/2 starters");
    assert.equal(buttons[1].disabled,true);
    formation.change("4-5-1");
    assert.equal(groups[2].counter.textContent,"3/5 starters");
    assert.equal(groups[3].counter.textContent,"3/1 starters");
});
