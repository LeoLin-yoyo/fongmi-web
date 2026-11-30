import { test, expect, type Page } from '@playwright/test'

/** 首页聚合浏览 e2e：真实后端 + 真实源站。
 *  首页已融合原聚合页（分类桶 / 合并列表 / 优选常用源），不再有独立 /agg 页面。 */
test.describe('首页聚合浏览', () => {
  test.beforeEach(async ({ page }) => {
    // 关闭「新标签页播放」，保证点卡片是同页跳转（便于断言 URL）
    await page.addInitScript(() => {
      localStorage.setItem('fongmi_play_open_prefs', JSON.stringify({ vod: false, local: false }))
    })
  })

  async function openHome(page: Page) {
    await page.goto('/')
    await expect(page.locator('.home-page .page-title')).toHaveText('今天看点什么', { timeout: 15000 })
  }

  test('首页加载：聚合分类与卡片，无独立常用源', async ({ page }) => {
    await openHome(page)

    const chips = page.locator('.class-chips .chip')
    await expect(chips.first()).toBeVisible({ timeout: 15000 })
    await expect.poll(async () => chips.count(), { timeout: 30000 }).toBeGreaterThanOrEqual(6)

    await expect.poll(
      async () => page.locator('.media-grid .media-card').count(),
      { timeout: 60000 },
    ).toBeGreaterThan(0)

    // 首页不再有单独的常用源区块，浏览维度统一为聚合
    await expect(page.locator('.home-section', { hasText: '我的常用源' })).toHaveCount(0)

    // 页头统计来自聚合目录
    await expect(page.locator('.home-page .page-sub')).toContainText('个聚合源')
  })

  test('切换分类桶会刷新列表', async ({ page }) => {
    await openHome(page)
    await expect.poll(
      async () => page.locator('.media-grid .media-card').count(),
      { timeout: 60000 },
    ).toBeGreaterThan(0)

    const movieChip = page.locator('.class-chips .chip', { hasText: '电影' })
    await expect(movieChip).toBeVisible({ timeout: 15000 })
    await movieChip.click()

    await expect(movieChip).toHaveClass(/active/)
    await expect.poll(
      async () => page.locator('.media-grid .media-card').count(),
      { timeout: 60000 },
    ).toBeGreaterThan(0)
  })

  test('点卡片进详情并真实播放', async ({ page }) => {
    await openHome(page)
    await expect.poll(
      async () => page.locator('.class-chips .chip').count(),
      { timeout: 30000 },
    ).toBeGreaterThanOrEqual(6)

    // 先切到「电影」桶：分类过滤后不会混入体育/赛事等时效性条目，播放更稳
    const movieChip = page.locator('.class-chips .chip', { hasText: '电影' })
    await movieChip.click()
    await expect.poll(
      async () => page.locator('.media-grid .media-card').count(),
      { timeout: 60000 },
    ).toBeGreaterThan(0)

    await page.locator('.media-grid .media-card').first().click()
    await expect(page).toHaveURL(/\/detail\//, { timeout: 15000 })

    const episodes = page.locator('.ep-btn')
    await expect.poll(async () => episodes.count(), { timeout: 60000 }).toBeGreaterThan(0)

    await episodes.first().click()
    const video = page.locator('.player-container video')
    await expect(video).toBeVisible({ timeout: 30000 })
    await expect.poll(
      async () => video.evaluate((el: HTMLVideoElement) => el.currentTime || 0),
      { timeout: 90000, intervals: [1000] },
    ).toBeGreaterThan(0)
  })
})
