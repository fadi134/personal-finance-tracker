import test from 'node:test';
import assert from 'node:assert/strict';
import {saveToken,getToken,removeToken,invalidateToken,isAuthenticated} from '../src/utils/auth.js';
const store = new Map();
globalThis.localStorage = {getItem: k => store.get(k) ?? null,setItem: (k,v) => store.set(k,v),removeItem: k => store.delete(k)};
test('token lifecycle', () => {saveToken('abc'); assert.equal(getToken(),'abc'); assert.equal(isAuthenticated(),true); removeToken(); assert.equal(isAuthenticated(),false);});
test('stale unauthorized response preserves new token', () => {saveToken('new'); assert.equal(invalidateToken('Bearer old'),false); assert.equal(getToken(),'new');});
test('current unauthorized response clears token', () => {saveToken('current'); assert.equal(invalidateToken('Bearer current'),true); assert.equal(getToken(),null);});
test('invalid token rejected', () => {assert.throws(()=>saveToken(''));});
