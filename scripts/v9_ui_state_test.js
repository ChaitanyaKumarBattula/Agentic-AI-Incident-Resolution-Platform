/* Node-only UI state harness. No real browser/network. Exercises actual dashboard handlers. */
'use strict';
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const elements=new Map();
function element(tag='div'){
 return {tag,value:'',textContent:'',className:'',hidden:false,disabled:false,selectedIndex:0,children:[],events:{},classList:{toggle(){}},addEventListener(name,fn){this.events[name]=fn},append(...args){this.children.push(...args)},replaceChildren(...args){this.children=args;this.textContent=''}};
}
const el=id=>{if(!elements.has(id))elements.set(id,element());return elements.get(id)};
const makeCase=(id,status='IN PROGRESS')=>({id,status,description:'Demo',severity:'P4',source:'manual',profile:'v3_isolated_fixture'});
const response=(body,status=200)=>({ok:status>=200&&status<300,json:async()=>body});
let ledger=null,seq=0,slow=false,completeInvestigation;
async function fetch(path,options={}){
 if(path.endsWith('/session'))return response({detail:'Unauthorized'},401);
 if(path.endsWith('/fixtures')){ledger=makeCase('case-'+(++seq));return response(ledger,201)}
 if(path.includes('/reports/'))return response({case:ledger,timeline:[]});
 if(path.endsWith('/investigate')){const pending={...ledger,status:'PENDING APPROVAL',plan_hash:'a'.repeat(64),revision:1};if(slow)return new Promise(resolve=>{completeInvestigation=()=>resolve(response(pending))});ledger=pending;return response(ledger)}
 if(path.endsWith('/cancel')){ledger={...ledger,status:'ESCALATED',cancelled:true};return response(ledger)}
 if(path.endsWith('/decision')){const body=JSON.parse(options.body);assert.deepEqual(Object.keys(body).sort(),['decision','plan_hash']);if(body.decision==='approve')ledger={...ledger,status:'IN PROGRESS',grant_id:'g'.repeat(32)};else if(body.decision==='reject')ledger={...ledger,status:'REJECTED'};else ledger={...ledger,revision:ledger.revision+1,plan_hash:'b'.repeat(64)};return response(ledger)}
 if(path.endsWith('/execute')){ledger={...ledger,status:'RESOLVED'};return response(ledger)}
 throw Error('Unexpected test request '+path);
}
const context=vm.createContext({console,document:{getElementById:el,createElement:element,querySelectorAll:()=>[],addEventListener(){}},window:{addEventListener(){}},fetch,clearInterval(){},setInterval(){},setTimeout,location:{reload(){}}});
vm.runInContext(fs.readFileSync('dashboard/dashboard.js','utf8'),context);
function state(id,enabled){assert.equal(el(id).disabled,!enabled,`${id} should be ${enabled?'enabled':'disabled'}`)}
const click=id=>el(id).events.click();
(async()=>{
 vm.runInContext("pageMode='manual';activeUser='DemoEngineer';buttons()",context);
 state('fixture',true);state('investigate',false);state('cancel',false);
 await click('fixture');state('fixture',false);state('investigate',true);state('cancel',true);
 slow=true;const outstanding=click('investigate');state('fixture',false);state('investigate',false);state('cancel',true);
 await click('cancel');state('fixture',true);state('investigate',false);state('cancel',false);assert.equal(el('cid').value,'');assert.equal(el('result').textContent,'No active incident.');
 completeInvestigation();await outstanding;assert.equal(el('cid').value,'');assert.equal(el('result').textContent,'No active incident.');
 slow=false;await click('fixture');await click('investigate');state('approve',true);state('reject',true);state('more',true);state('execute',false);state('fixture',false);state('investigate',false);
 await click('more');assert.equal(ledger.revision,2);state('approve',true);
 await click('approve');state('approve',false);state('execute',true);state('investigate',false);
 await click('execute');assert.equal(ledger.status,'RESOLVED');state('fixture',true);state('investigate',false);state('cancel',false);
 console.log('PASS: manual registration/investigation controls, cancellation and late-response suppression, request evidence, approval and execution');
 ledger={...makeCase('auto-1','PENDING APPROVAL'),source:'automatic',plan_hash:'a'.repeat(64)};context.autoCase=ledger;
 vm.runInContext("pageMode='auto';render(autoCase);buttons()",context);state('fixture',false);state('investigate',false);state('approve',true);state('reject',true);state('more',true);
 await click('reject');assert.equal(ledger.status,'REJECTED');state('approve',false);state('execute',false);
 console.log('PASS: automatic detection uses identical decision handler without secondary credentials');
})().catch(e=>{console.error(e);process.exitCode=1});
