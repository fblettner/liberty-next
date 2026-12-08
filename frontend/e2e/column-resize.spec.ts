// Column resize in the data grid (DataTable): a header's right border dragged widens its column, the other
// columns keep the width they had on screen, the release does not sort, a header still reorders by drag, and
// "Auto widths" gives the columns back to their content. Read-only (nothing saved).
import { test, expect, type Page } from '@playwright/test'
import { openScreen } from './support'

const widths = (page: Page) => page.locator('thead th[data-col]').evaluateAll((ths) =>
  Object.fromEntries(ths.map((th) => [(th as HTMLElement).dataset.col!, Math.round(th.getBoundingClientRect().width)])))

test('a column resized by its header border; the others keep their width; Auto widths puts content-fit back', async ({ context }) => {
  const page = await openScreen(context, 'nomajde', 'jde_health')
  await page.getByRole('button', { name: 'Run', exact: true }).click()
  await expect(page.locator('tbody tr').first()).toBeVisible()
  const before = await widths(page)
  const ids = Object.keys(before)
  expect(ids.length).toBeGreaterThan(2)
  const [target, other] = [ids[1], ids[2]]
  const head = page.locator(`thead th[data-col="${target}"]`)
  const handle = head.locator('span[title="Drag to resize the column"]')
  const box = (await handle.boundingBox())!
  const sortedBefore = await head.getAttribute('aria-sort')

  // drag the border 80 px to the right
  await page.mouse.move(box.x + box.width / 2, box.y + box.height / 2)
  await page.mouse.down()
  await page.mouse.move(box.x + box.width / 2 + 40, box.y + box.height / 2, { steps: 4 })
  await page.mouse.move(box.x + box.width / 2 + 80, box.y + box.height / 2, { steps: 4 })
  await page.mouse.up()

  const after = await widths(page)
  expect(after[target]).toBeGreaterThanOrEqual(before[target] + 70)            // widened by the drag
  expect(Math.abs(after[other] - before[other])).toBeLessThanOrEqual(2)          // the others keep their width
  expect(await page.locator('table').first().evaluate((t) => getComputedStyle(t).tableLayout)).toBe('fixed')
  expect(await head.getAttribute('aria-sort')).toBe(sortedBefore)                // the release did not sort
  await expect(page.locator('thead th[data-col] svg.lucide-arrow-up, thead th[data-col] svg.lucide-arrow-down')).toHaveCount(0)

  // a header still reorders by drag (the handle does not take that over)
  const [a, b] = [ids[1], ids[3]]
  await page.locator(`thead th[data-col="${a}"]`).dragTo(page.locator(`thead th[data-col="${b}"]`))
  const order = await page.locator('thead th[data-col]').evaluateAll((ths) => ths.map((th) => (th as HTMLElement).dataset.col))
  expect(order.indexOf(a)).toBeGreaterThan(order.indexOf(ids[2]))

  // Auto widths: content-fit again
  await page.getByRole('button', { name: /Columns/ }).first().click()
  await page.getByRole('button', { name: 'Auto widths' }).click()
  expect(await page.locator('table').first().evaluate((t) => getComputedStyle(t).tableLayout)).toBe('auto')
})
