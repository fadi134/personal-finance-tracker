import {test} from 'node:test';
import assert from 'node:assert/strict';
import {validateFile,importSummary} from '../src/utils/importResult.js';
test('file limits and extension',()=>{assert.equal(validateFile({name:'A.PDF',size:10*1024*1024},'pdf'),'');assert.ok(validateFile({name:'a.csv',size:5*1024*1024+1},'csv'));assert.ok(validateFile({name:'a.pdf',size:1},'csv'));});
test('OCR preview is not an import summary',()=>assert.equal(importSummary({confirmation_required:true},'pdf'),null));
test('CSV nested summary',()=>assert.deepEqual(importSummary({summary:{total_rows:5,imported:2,duplicates:1,merged_with_manual:1,failed:1},needs_review:2},'csv'),{parsed:5,imported:2,duplicates:1,merged:1,failed:1,review:2}));
test('PDF summary',()=>assert.equal(importSummary({parsed:3,imported:1,skipped_duplicates:2},'pdf').duplicates,2));
