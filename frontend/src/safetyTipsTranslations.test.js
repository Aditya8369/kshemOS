import test from 'node:test';
import assert from 'node:assert/strict';
import { EMERGENCY_ACTIONS, SAFETY_CATEGORIES, TRUSTED_REPORTING_DIRECTORY } from './safetyTipsData.js';
import {
  translateEmergencyActions,
  translateSafetyCategories,
  translateReportingDirectory,
  getSafetyTipLabel
} from './safetyTipsTranslations.js';

test('English remains the default language', () => {
  assert.equal(translateEmergencyActions(EMERGENCY_ACTIONS, 'en'), EMERGENCY_ACTIONS);
  assert.equal(translateSafetyCategories(SAFETY_CATEGORIES, 'en'), SAFETY_CATEGORIES);
});

test('Hindi translates every emergency action', () => {
  const translated = translateEmergencyActions(EMERGENCY_ACTIONS, 'hi');
  assert.equal(translated.length, EMERGENCY_ACTIONS.length);
  assert.ok(translated.every((item) => item.title !== EMERGENCY_ACTIONS.find((original) => original.id === item.id).title));
});

test('Hindi translates all five safety categories and their tips', () => {
  const translated = translateSafetyCategories(SAFETY_CATEGORIES, 'hi');
  assert.equal(Object.keys(translated).length, 5);

  for (const category of Object.values(translated)) {
    assert.ok(category.name);
    assert.ok(category.summary);
    assert.ok(category.immediateActions.every((action) => action.rule && action.why));
    assert.ok(category.preventionTips.every(Boolean));
  }
});

test('missing translation values safely fall back to English', () => {
  const custom = {
    custom: {
      id: 'custom',
      name: 'Custom',
      summary: 'English fallback',
      immediateActions: [{ rule: 'Original rule', why: 'Original reason' }],
      preventionTips: ['Original tip']
    }
  };

  const translated = translateSafetyCategories(custom, 'hi');
  assert.equal(translated.custom.name, 'Custom');
  assert.equal(translated.custom.immediateActions[0].rule, 'Original rule');
});

test('language labels switch between English and Hindi', () => {
  assert.equal(getSafetyTipLabel('all', 'en'), 'All Categories');
  assert.equal(getSafetyTipLabel('all', 'hi'), 'सभी श्रेणियां');
  assert.match(getSafetyTipLabel('all', 'hi'), /[\u0900-\u097F]/);
  assert.doesNotMatch(getSafetyTipLabel('all', 'hi'), /\?{3,}/);
});

test('Hindi translates all trusted reporting directory entries', () => {
  const translated = translateReportingDirectory(TRUSTED_REPORTING_DIRECTORY, 'hi');

  assert.equal(translated.length, TRUSTED_REPORTING_DIRECTORY.length);

  for (const entry of translated) {
    const original = TRUSTED_REPORTING_DIRECTORY.find((item) => item.id === entry.id);
    assert.notEqual(entry.title, original.title);
    assert.match(entry.title, /[\u0900-\u097F]/);
    assert.ok(entry.description);
    assert.ok(entry.actionLabel);
  }
});
