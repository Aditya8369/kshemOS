import test from 'node:test'
import assert from 'node:assert/strict'
import { validateCitizenReport } from './citizenReportValidation.js'

const validReport = {
  name: 'Test Citizen',
  email: 'citizen@example.com',
  category: 'scam_call',
  region: 'Rajasthan',
  description: 'I received a suspicious call claiming to be from the police.',
}

test('accepts a valid citizen report', () => {
  assert.deepEqual(validateCitizenReport(validReport), {})
})

test('rejects empty required fields', () => {
  const errors = validateCitizenReport({
    ...validReport,
    name: '',
    category: '',
    region: '',
    description: '',
  })

  assert.ok(errors.name)
  assert.ok(errors.category)
  assert.ok(errors.region)
  assert.ok(errors.description)
})

test('rejects descriptions shorter than 20 characters', () => {
  const errors = validateCitizenReport({
    ...validReport,
    description: 'Too short',
  })

  assert.match(errors.description, /20 characters/)
})

test('rejects descriptions longer than 2000 characters', () => {
  const errors = validateCitizenReport({
    ...validReport,
    description: 'a'.repeat(2001),
  })

  assert.match(errors.description, /2,000 characters/)
})

test('rejects invalid email addresses when provided', () => {
  const errors = validateCitizenReport({
    ...validReport,
    email: 'invalid-email',
  })

  assert.ok(errors.email)
})

test('allows an empty optional email address', () => {
  assert.deepEqual(
    validateCitizenReport({ ...validReport, email: '' }),
    {}
  )
})

test('rejects names longer than 100 characters', () => {
  const errors = validateCitizenReport({
    ...validReport,
    name: 'a'.repeat(101),
  })

  assert.ok(errors.name)
})


test('rejects unsupported incident categories', () => {
  const errors = validateCitizenReport({
    ...validReport,
    category: 'unknown_category',
  })

  assert.match(errors.category, /supported incident category/)
})

test('accepts all supported incident categories', () => {
  for (const category of ['scam_call', 'counterfeit', 'fraud_tx', 'other']) {
    assert.deepEqual(
      validateCitizenReport({ ...validReport, category }),
      {}
    )
  }
})
