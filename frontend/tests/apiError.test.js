import { test } from 'node:test';
import assert from 'node:assert/strict';
import { getApiError } from '../src/utils/apiError.js';

test('FastAPI login error', () => assert.equal(getApiError({response:{data:{detail:'Invalid email or password.'}}}), 'Invalid email or password.'));
test('FastAPI validation errors', () => assert.equal(getApiError({response:{data:{detail:[{msg:'Invalid email'},{msg:'Required'}]}}}), 'Invalid email; Required'));
test('network failure', () => assert.match(getApiError({request:{}}), /Cannot reach/));
test('unknown error', () => assert.equal(getApiError({}, 'Fallback'), 'Fallback'));
