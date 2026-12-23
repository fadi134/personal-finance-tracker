import test from 'node:test';
import assert from 'node:assert/strict';
import {collectPages} from '../src/utils/pagination.js';
test('loads beyond first page', async () => {
 const data = Array.from({length: 2001}, (_,id)=>({id}));
 assert.deepEqual(await collectPages(({offset,limit})=>data.slice(offset,offset+limit)),data);
});
test('exact page boundary requests final empty page', async()=>{
 const offsets=[]; await collectPages(({offset})=>{offsets.push(offset);return offset?[]:[{id:1},{id:2}]},{limit:2}); assert.deepEqual(offsets,[0,2]);
});
test('rejects duplicate IDs across pages', async()=>{await assert.rejects(collectPages(()=>[{id:1}],{limit:1}),/changed/);});
test('rejects malformed page', async()=>{await assert.rejects(collectPages(()=>({})),/Invalid/);});
test('honours cancellation', async()=>{const c=new AbortController();c.abort();await assert.rejects(collectPages(()=>{throw Error('called');},{signal:c.signal}),{name:'AbortError'});});
