import { expect, test as base, type Page } from '@playwright/test'

const REVIEWER = 'Test Reviewer'
const CODE = 't3st access code'

const signIn = async (page: Page) => {
  await page.getByLabel('Your name').fill(REVIEWER)
  await page.getByLabel('Access code').fill(CODE)
  await page.getByRole('button', { name: 'Sign in' }).click()
  await expect(page.getByText(`Signed in as ${REVIEWER}`)).toBeVisible()
}

// Every test starts signed in, and fails if the page logs an error or an API call fails unexpectedly.
const test = base.extend<{ page: Page }>({
  page: async ({ page }, runTest) => {
    const problems: string[] = []
    page.on('pageerror', (error) => problems.push(error.message))
    page.on('console', (message) => {
      if (message.type() === 'error') problems.push(message.text())
    })
    page.on('response', (response) => {
      if (response.status() >= 400) problems.push(`${response.status()} ${response.url()}`)
    })
    await page.goto('/')
    await signIn(page)
    await runTest(page)
    expect(problems).toEqual([])
  },
})

const open = async (page: Page, name: string) => {
  await page.locator('.rail nav a', { hasText: name }).click()
  await expect(page.getByRole('heading', { name, level: 1 })).toBeVisible()
}

/** Boxes that overlap each other, and lines that run behind a box they do not belong to. */
const graphCollisions = (page: Page) =>
  page.evaluate(() => {
    const boxes = [...document.querySelectorAll<HTMLElement>('[data-node]')].map((element) => ({
      id: element.dataset.node!,
      rect: element.getBoundingClientRect(),
    }))
    const found: string[] = []
    boxes.forEach((a, index) => {
      for (const b of boxes.slice(index + 1)) {
        if (a.rect.left < b.rect.right && b.rect.left < a.rect.right && a.rect.top < b.rect.bottom && b.rect.top < a.rect.bottom) {
          found.push(`${a.id} overlaps ${b.id}`)
        }
      }
    })
    const paths = [...document.querySelectorAll<SVGPathElement>('.graph-lines > path')]
    for (const path of paths) {
      const base = path.ownerSVGElement!.getBoundingClientRect()
      const length = path.getTotalLength()
      for (let step = 0; step <= 60; step += 1) {
        const point = path.getPointAtLength((length * step) / 60)
        const x = point.x + base.left
        const y = point.y + base.top
        for (const { id, rect } of boxes) {
          if (id === path.dataset.from || id === path.dataset.to) continue
          if (x > rect.left && x < rect.right && y > rect.top && y < rect.bottom) {
            found.push(`${path.dataset.from} to ${path.dataset.to} runs behind ${id}`)
          }
        }
      }
    }
    return { lines: paths.length, found: [...new Set(found)] }
  })

base('Sign-in is required, checks the code, and can be ended', async ({ page }) => {
  await page.goto('/#facts')
  await expect(page.getByRole('heading', { name: 'Legal Research Explorer' })).toBeVisible()
  await expect(page.getByText('Prepared for Test & Client LLP')).toBeVisible()
  await expect(page.getByText(/MOCK DATA/)).toBeVisible()
  await page.getByLabel('Your name').fill(REVIEWER)
  await page.getByLabel('Access code').fill('not the code')
  await page.getByRole('button', { name: 'Sign in' }).click()
  await expect(page.getByRole('alert')).toHaveText('That access code is not correct.')
  await signIn(page)
  await expect(page.getByRole('heading', { name: 'Fact Review', level: 1 })).toBeVisible()

  // A session that ended elsewhere returns to sign-in instead of failing quietly.
  await page.context().clearCookies()
  await page.locator('.rail nav a', { hasText: 'Ask a Question' }).click()
  await expect(page.getByLabel('Your name')).toBeVisible()
  await signIn(page)
  await page.getByRole('button', { name: 'Sign out' }).click()
  await expect(page.getByLabel('Your name')).toBeVisible()
})

base('A server that does not respond is explained in plain words', async ({ page }) => {
  await page.route('**/api/documents', (route) => route.fulfill({ status: 502, contentType: 'text/html', body: '<html>Bad gateway</html>' }))
  await page.goto('/')
  await signIn(page)
  await expect(page.getByRole('alert')).toHaveText('The server is not responding. Wait a minute and try again.')
})

test('Decisions opens every decision and follows citations', async ({ page }) => {
  await page.getByText('Limitations of this demonstration').click()
  await expect(page.locator('.banner li').first()).toBeVisible()
  await expect(page.locator('.decision-list button')).toHaveCount(8)
  await page.locator('.decision-list').getByRole('button', { name: /Harquinda/ }).click()
  await expect(page.getByRole('heading', { name: /Harquinda Systems/ })).toBeVisible()
  await expect(page.getByText('¶ 5')).toBeVisible()
  await page.locator('.citations').getByRole('button', { name: /Brennivar/ }).click()
  await expect(page.getByRole('heading', { name: /Brennivar Medical/ })).toBeVisible()
})

for (const width of [1440, 1100, 900]) {
  test(`Knowledge graph has no collisions at ${width} pixels wide`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 })
    await open(page, 'Case Connections')
    // Five citations and four pairs of decisions that share an issue.
    await expect(page.locator('.graph-lines > path')).toHaveCount(9)
    expect((await graphCollisions(page)).found).toEqual([])

    const names = await page.getByLabel('Show').locator('option').allTextContents()
    expect(names).toHaveLength(9)
    for (const name of names.slice(1)) {
      await page.getByLabel('Show').selectOption({ label: name })
      await expect(page.locator('.node.current')).toContainText(name)
      const boxes = await page.locator('[data-node]').count()
      await expect(page.locator('.graph-lines > path')).toHaveCount(boxes - 1)
      expect((await graphCollisions(page)).found, name).toEqual([])
    }
  })
}

test('Knowledge graph moves between linked decisions', async ({ page }) => {
  await open(page, 'Case Connections')
  await expect(page.locator('.overview .node')).toHaveCount(6)
  await page.locator('.overview').getByRole('button', { name: /Harquinda/ }).click()
  await expect(page.locator('.node.current')).toContainText('Harquinda Systems')
  await page.locator('.node.cited').getByRole('button', { name: 'Brennivar Medical' }).click()
  await expect(page.locator('.node.current')).toContainText('Brennivar Medical')
  await page.getByRole('button', { name: 'Back to all decisions' }).click()
  await expect(page.locator('.overview .node')).toHaveCount(6)
})

test('Case Connections shows tables and the similarity map', async ({ page }) => {
  await open(page, 'Case Connections')
  await page.getByRole('button', { name: 'Tables', exact: true }).click()
  await expect(page.locator('tbody tr')).toHaveCount(8)
  await page.getByRole('button', { name: 'Chunks', exact: true }).click()
  await expect(page.locator('tbody tr')).toHaveCount(40)
  await page.getByRole('button', { name: 'Similarity map', exact: true }).click()
  await page.getByText('The numbers stored for this passage').click()
  await expect(page.getByText('48 of 48 values match')).toBeVisible()
  await expect(page.locator('svg.projection circle')).toHaveCount(40)
  await page.getByRole('button', { name: 'Fendaro Freight, ¶ 1' }).click()
  await expect(page.locator('blockquote')).toContainText('Fendaro Freight')
})

test('Compare Searches shows five methods side by side with equal limits', async ({ page }) => {
  await open(page, 'Compare Searches')
  await page.getByRole('button', { name: 'Compare', exact: true }).click()
  await expect(page.locator('.matrix thead th')).toHaveCount(6)
  await expect(page.locator('.matrix tbody tr')).toHaveCount(5)
  await page.locator('.hit').filter({ hasText: 'graph link' }).first().click()
  await expect(page.locator('.passage')).toContainText(/Cited by|Shares an issue/)

  await page.getByLabel('Agency').selectOption('Mock Maritime Agency')
  await page.getByRole('button', { name: 'Compare', exact: true }).click()
  await expect(page.locator('.hit', { hasText: 'Brennivar' })).toHaveCount(0)
  await expect(page.locator('.hit').first()).toContainText('Harquinda')

  // An unrelated question says so instead of showing whatever is nearest.
  await page.getByLabel('Agency').selectOption('')
  await page.getByRole('textbox', { name: 'Question' }).fill('best pizza recipe')
  await page.getByRole('button', { name: 'Compare', exact: true }).click()
  await expect(page.getByText(/Nothing in this collection matches/)).toBeVisible()
  await expect(page.locator('.hit')).toHaveCount(0)
})

test('Ask a Question runs a different workflow for each kind of question', async ({ page }) => {
  await open(page, 'Ask a Question')
  const ask = async (question: string, workflow: string, stage: string) => {
    await page.getByRole('textbox', { name: 'Question' }).fill(question)
    await page.getByRole('button', { name: 'Draft an answer' }).click()
    await expect(page.getByRole('heading', { name: question, level: 2 })).toBeVisible()
    await expect(page.locator('.pill.workflow')).toHaveText(workflow)
    await page.getByRole('button', { name: stage }).click()
    await expect(page.getByRole('heading', { name: stage, exact: true })).toBeVisible()
  }
  await ask('When may a late proposal still be considered?', 'Answer from passages', 'Follow citations and issues')
  // Passages reached through a citation say so, and every passage gives its paragraph.
  await expect(page.locator('.answer')).toContainText('Added through the knowledge graph')
  await expect(page.locator('.answer')).toContainText('MOCK-106, Harquinda Systems (mock), ¶ 4:')
  await ask('Compare Qdrant and pgvector on price realism', 'Search comparison', 'Run all five searches')
  await ask('Which parties requested relief?', 'Answer from approved facts', 'Read the fact record')
  await ask('Which parties were involved in the Science Agency protest?', 'Answer from passages', 'Draft the answer')
  await expect(page.locator('.answer')).toContainText('Quorrell Research')
  await expect(page.locator('.answer')).not.toContainText('Harquinda')

  await page.getByRole('button', { name: 'Mark as reviewed' }).click()
  await expect(page.locator('.pill.approved')).toContainText(`reviewed by ${REVIEWER}`)
  await page.reload()
  const newest = page.locator('tbody tr').first()
  await expect(newest).toContainText(`reviewed by ${REVIEWER}`)
  await newest.getByRole('button').click()
  await page.getByRole('button', { name: 'Undo review' }).click()
  await expect(page.locator('.pill.pending')).toHaveText('awaiting attorney review')
})

test('Work is kept when another workspace is opened, and Back returns to it', async ({ page }) => {
  await open(page, 'Ask a Question')
  await page.getByRole('textbox', { name: 'Question' }).fill('A half-finished question')
  await open(page, 'Decisions')
  await page.goBack()
  await expect(page.getByRole('heading', { name: 'Ask a Question', level: 1 })).toBeVisible()
  await expect(page.getByRole('textbox', { name: 'Question' })).toHaveValue('A half-finished question')
  await expect(page).toHaveTitle('Ask a Question · Legal Research Explorer')
})

test('Fact Review supports, freezes, reopens, then withholds a conclusion', async ({ page }) => {
  await open(page, 'Fact Review')
  await page.getByRole('button', { name: 'Start a new review' }).click()
  await expect(page.locator('.pill.pending')).toHaveCount(13)
  const freeze = page.getByRole('button', { name: 'Freeze the record' })
  await expect(freeze).toBeDisabled()

  // Approve as fast as the browser allows. Every approval must be saved.
  await page.getByRole('button', { name: 'Approve', exact: true }).evaluateAll((buttons) => {
    for (const button of buttons) (button as HTMLButtonElement).click()
  })
  await expect(page.getByText('13 of 13 facts reviewed')).toBeVisible()
  await freeze.click()
  await expect(page.getByText(`Frozen by ${REVIEWER}`)).toBeVisible()
  await expect(page.getByRole('textbox')).toHaveCount(0)
  const supported = page.locator('.conclusions .pill', { hasText: 'supported' })
  await expect(supported).toHaveCount(3)

  await page.getByRole('button', { name: 'Reopen for changes' }).click()
  // Regression: reopening did not record who reopened the record.
  await expect(page.getByText(`Reopened by ${REVIEWER}`)).toBeVisible()
  const receipt = page.getByRole('article', { name: 'Time received' })
  await receipt.getByRole('textbox').fill('')
  await expect(receipt.getByRole('button', { name: 'Approve' })).toBeDisabled()
  await expect(receipt.getByText('A fact cannot be blank.')).toBeVisible()
  await receipt.getByRole('textbox').fill('The agency server recorded receipt at 1:50 p.m.')
  await receipt.getByRole('button', { name: 'Approve' }).click()
  await expect(receipt.getByText(/Does not match the decision/).first()).toBeVisible()
  await expect(page.getByText(/1:50 p\.m\. is not after the 2:00 p\.m\. deadline/).first()).toBeVisible()
  await expect(supported).toHaveCount(1)

  // The frozen copy still shows what was frozen.
  await page.reload()
  await expect(page.getByText(/Does not match the decision/).first()).toBeVisible()
  await page.locator('.saved-reviews button').first().click()
  await expect(page.getByText('This copy is permanent')).toBeVisible()
  await expect(page.getByRole('article', { name: 'Time received' })).toContainText('2:04 p.m.')
  await expect(supported).toHaveCount(3)
  await page.getByRole('button', { name: 'Back to the current review' }).click()
  await page.getByRole('button', { name: 'Start a new review' }).click()
  await expect(page.locator('.pill.pending')).toHaveCount(13)
  await expect(page.getByText('Reopened by')).toHaveCount(0)
})

test('Search Accuracy compares all methods in one table', async ({ page }) => {
  await open(page, 'Search Accuracy')
  await page.getByRole('button', { name: 'Measure accuracy' }).click()
  await expect(page.locator('.benchmark thead th')).toHaveCount(6)
  await expect(page.locator('.benchmark tbody tr')).toHaveCount(8)
  await expect(page.getByText(/cited-authority questions from/)).toBeVisible()
})

test('No workspace scrolls sideways on a phone', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 800 })
  const names = await page.locator('.rail nav a').evaluateAll((links) => links.map((link) => link.firstChild!.textContent!))
  expect(names).toHaveLength(6)
  for (const name of names) {
    await open(page, name)
    await page.waitForLoadState('networkidle')
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)
    expect(overflow, name).toBeLessThanOrEqual(0)
  }
})
