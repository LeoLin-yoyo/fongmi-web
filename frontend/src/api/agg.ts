import request from './request'

/** 聚合浏览：分类桶 / 合并列表 / 聚合搜索 / 同名多源优选 */
export const aggAPI = {
  classes: () => request.get('/agg/classes'),
  list: (bucket: string, pg = 1) =>
    request.get('/agg/list', { params: { bucket, pg } }),
  search: (wd: string, pg = 1) =>
    request.get('/agg/search', { params: { wd, pg } }),
  sources: (name: string, exclude = '', limit = 8) =>
    request.get('/agg/sources', { params: { name, exclude, limit } }),
  status: () => request.get('/agg/status'),
  catalog: () => request.get('/agg/catalog', { timeout: 60000 }),
  categories: () => request.get('/agg/categories'),
  addCategory: (data: { name: string; kws: string[]; xkws: string[] }) =>
    request.post('/agg/categories', data),
  updateCategory: (name: string, data: { name: string; kws: string[]; xkws: string[] }) =>
    request.put(`/agg/categories/${encodeURIComponent(name)}`, data),
  deleteCategory: (name: string) =>
    request.delete(`/agg/categories/${encodeURIComponent(name)}`),
  refresh: (fetchClasses = true) =>
    request.post('/agg/refresh', null, {
      params: { fetch_classes: fetchClasses },
      timeout: 180000,
    }),
  probe: (limit = 12, samples = 2) =>
    request.post('/agg/probe', null, {
      params: { limit, samples },
      timeout: 180000,
    }),
}
