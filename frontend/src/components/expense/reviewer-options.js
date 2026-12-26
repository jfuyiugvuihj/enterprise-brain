export function departmentChoices(departments = []) {
  return departments.map(row => ({ value: row.key, label: row.name }))
}

// Start with the operation's already filtered pool. The dropdown only adds
// display names and department labels, never more candidates.
export function reviewerOptions(accounts, departments = []) {
  const names = new Map(departments.map(row => [row.key, row.name]))
  return accounts.map(account => ({
    value: account.username,
    label: [...new Set([account.display_name, account.username, names.get(account.department)].filter(Boolean))].join(' · '),
  }))
}
