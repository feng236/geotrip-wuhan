import { readFileSync } from 'node:fs'
import { computeBudgetSummary } from '../src/domain/tripEdits.js'

const cases = JSON.parse(readFileSync(0, 'utf8'))
const results = {}
for (const [id, f] of Object.entries(cases)) {
  const days = Array.from({ length: f.days }, (_, i) => ({ dayIndex: i + 1, nodes: [], lodgings: [] }))
  days.at(-1).lodgings.push({ name: '酒店', estimatedCost: f.price, rooms: f.rooms })
  const budget = computeBudgetSummary(days, { people: f.people, budgetIncludesHotel: !f.outside })
  const cost = (f.price ?? 0) * (f.rooms ?? Math.ceil(f.people / 2))
  results[id] = {
    passed: budget.breakdown.hotel === (f.outside ? 0 : cost)
      && budget.hotelCostOutsideBudget === (f.outside ? cost : 0)
      && budget.isCostComplete === (f.price !== null)
      && budget.missingTransportLegs === 0,
    hotel: budget.breakdown.hotel, outside: budget.hotelCostOutsideBudget,
    complete: budget.isCostComplete,
  }
}
process.stdout.write(JSON.stringify(results))
