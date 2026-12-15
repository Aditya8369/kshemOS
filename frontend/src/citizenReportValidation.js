const EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@]+$/

export function validateCitizenReport(values) {
  const errors = {}

  const name = String(values.name ?? '').trim()
  const email = String(values.email ?? '').trim()
  const category = String(values.category ?? '').trim()
  const region = String(values.region ?? '').trim()
  const description = String(values.description ?? '').trim()

  if (!name) errors.name = 'Please enter your full name.'
  if (name.length > 100) errors.name = 'Name must be 100 characters or fewer.'

  if (email && !EMAIL.test(email)) {
    errors.email = 'Please enter a valid email address.'
  }

  if (!category) errors.category = 'Please select an incident category.'
  if (!region) errors.region = 'Please select your region.'

  if (!description) {
    errors.description = 'Please describe what happened.'
  } else if (description.length < 20) {
    errors.description = 'Description must contain at least 20 characters.'
  } else if (description.length > 2000) {
    errors.description = 'Description must be 2,000 characters or fewer.'
  }

  return errors
}
