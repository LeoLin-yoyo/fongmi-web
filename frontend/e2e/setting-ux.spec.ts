import { test, expect } from '@playwright/test'

test.describe('管理中心', () => {
  test('六个模块导航与概览统计', async ({ page }) => {
    await page.goto('/setting')
    await expect(page.locator('.page-title')).toHaveText('管理中心', { timeout: 15000 })

    const nav = page.locator('.manage-nav-item')
    await expect(nav).toHaveCount(6)
    await expect(page.locator('.manage-nav-item.active')).toContainText('概览')

    // 概览四张统计卡：点播配置 / 站点 / 聚合源 / 本地视频
    await expect(page.locator('.overview .stat-card')).toHaveCount(4)
    // 聚合分类桶（真实目录数据）
    await expect(page.locator('.bucket-card').first()).toBeVisible({ timeout: 30000 })
  })

  test('聚合中心：分类桶 + 源目录明细', async ({ page }) => {
    await page.goto('/setting#aggregation')
    await expect(page.locator('.manage-nav-item.active')).toContainText('聚合中心')

    await expect(page.locator('.agg-stat').first()).toBeVisible({ timeout: 30000 })
    await expect(page.locator('.bucket-row').first()).toBeVisible({ timeout: 30000 })
    // 源目录表格有真实数据行
    await expect.poll(
      async () => page.locator('.src-table tbody tr').count(),
      { timeout: 30000 },
    ).toBeGreaterThan(0)
    // 表格首行含来源徽标与可播率
    await expect(page.locator('.src-table tbody tr').first().locator('.tag')).toBeVisible()
  })

  test('订阅源：导入表单与配置列表', async ({ page }) => {
    await page.goto('/setting#sources')
    await expect(page.locator('.manage-nav-item.active')).toContainText('订阅源')
    await expect(page.locator('.n-tabs')).toBeVisible({ timeout: 15000 })
    await expect(page.locator('.config-list, .sources .empty-line').first()).toBeVisible({ timeout: 15000 })
  })

  test('hash 直达本地视频面板', async ({ page }) => {
    await page.goto('/setting#local')
    await expect(page.locator('.manage-nav-item.active')).toContainText('本地视频')
    await expect(page.locator('.dir-item, .local .empty-line').first()).toBeVisible({ timeout: 15000 })
    await expect(page.locator('.ext-player-section')).toBeVisible()
  })

  test('导航切换：hash 与高亮同步，播放面板保留两项开关', async ({ page }) => {
    await page.goto('/setting')
    await page.locator('.manage-nav-item', { hasText: '播放与代理' }).click()
    await expect(page).toHaveURL(/#playback/)
    await expect(page.locator('.manage-nav-item.active')).toContainText('播放与代理')
    await expect(page.locator('.pref-item')).toHaveCount(2)
    await expect(page.locator('.pref-item', { hasText: '点播视频' })).toBeVisible()
    await expect(page.locator('.pref-item', { hasText: '本地视频' })).toBeVisible()
  })

  test('聚合中心：分类桶可新增/编辑/删除，其它不可删除', async ({ page }) => {
    await page.goto('/setting#aggregation')
    await expect(page.locator('.bucket-row').first()).toBeVisible({ timeout: 30000 })

    // 「其它」是兜底分类：没有删除按钮
    const otherRow = page.locator('.bucket-row', { hasText: '其它' })
    await expect(otherRow).toBeVisible()
    await expect(otherRow.locator('button', { hasText: '删除' })).toHaveCount(0)
    await expect(otherRow.locator('.bucket-lock')).toBeVisible()

    const name = 'E2E临时分类'
    const renamed = 'E2E临时分类改'
    page.on('dialog', (d) => d.accept())

    try {
      // 新增分类
      await page.locator('.ps-actions button', { hasText: '新增分类' }).click()
      await expect(page.locator('.cat-modal')).toBeVisible({ timeout: 10000 })
      await page.locator('.cat-modal .cat-field input').first().fill(name)
      await page.locator('.cat-modal textarea').first().fill('E2E测试')
      await page.locator('.cat-modal .cat-actions button', { hasText: '保存' }).click()
      await expect(page.locator('.bucket-row', { hasText: name })).toBeVisible({ timeout: 30000 })

      // 编辑改名
      await page.locator('.bucket-row', { hasText: name }).locator('button', { hasText: '编辑' }).click()
      await expect(page.locator('.cat-modal')).toBeVisible()
      await page.locator('.cat-modal .cat-field input').first().fill(renamed)
      await page.locator('.cat-modal .cat-actions button', { hasText: '保存' }).click()
      await expect(page.locator('.bucket-row', { hasText: renamed })).toBeVisible({ timeout: 30000 })

      // 删除（内容归入「其它」）
      await page.locator('.bucket-row', { hasText: renamed }).locator('button', { hasText: '删除' }).click()
      await expect(page.locator('.bucket-row', { hasText: renamed })).toHaveCount(0, { timeout: 30000 })
    } finally {
      // 兜底清理（globalTeardown 还会按快照全量还原分类配置）
      await page.request.delete(`/api/agg/categories/${encodeURIComponent(name)}`).catch(() => {})
      await page.request.delete(`/api/agg/categories/${encodeURIComponent(renamed)}`).catch(() => {})
    }
  })
})
