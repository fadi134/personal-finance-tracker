import test from 'node:test';
import assert from 'node:assert/strict';
import {questionPayload, readAnswer} from '../src/utils/assistant.js';
test('question is trimmed and only question sent',()=>assert.deepEqual(questionPayload('  Am I over budget?  '),{question:'Am I over budget?'}));
test('reject blank and oversized questions',()=>{assert.throws(()=>questionPayload('  '));assert.throws(()=>questionPayload('a'.repeat(501)));});
test('preserve clarification and filter suggestions',()=>assert.deepEqual(readAnswer({answer:'Please confirm',status:'clarification_required',suggested_questions:['Try this',null],warnings:['Recorded data only']}),{answer:'Please confirm',status:'clarification_required',suggestions:['Try this'],warnings:['Recorded data only'],evidence:undefined}));
test('reject missing answer',()=>assert.throws(()=>readAnswer({}))); 
