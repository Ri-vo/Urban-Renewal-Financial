import { test } from 'node:test';
import { strict as assert } from 'node:assert';
import { alternative, assumptions, baseline, compare, validAssumptions, validPlan } from '../src/previews/spatial-studio/model';
test('same source/site physical quantities only, including valid zero change',()=>{assert.deepEqual(compare(baseline,baseline),{ok:true,units:0,footprint:0});assert.deepEqual(compare(baseline,alternative),{ok:true,units:18,footprint:600});});
test('cross-site, source mismatch, missing quantity and unsupported C1 scope suppress delta',()=>{for(const b of [{...alternative,site:'other'}, {...alternative,source:'v2'}, {...alternative,units:null}, {...alternative,scope:'unsupported' as const}]) assert.equal(compare(baseline,b).ok,false);});
test('input validity keeps zero units distinct from missing and rejects zero footprint',()=>{assert.equal(validPlan({...alternative,units:0}),true);assert.equal(validPlan({...alternative,units:null}),false);assert.equal(validPlan({...alternative,footprint:0}),false);assert.equal(validAssumptions(assumptions),true);assert.equal(validAssumptions({...assumptions,price:null}),false);});
