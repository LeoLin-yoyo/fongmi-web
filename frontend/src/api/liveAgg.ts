import request from './request'

/** 直播聚合：频道聚合、线路测活优选、分组分类 */
export const liveAggAPI = {
  status: () => request.get('/live/agg/status'),
  channels: (group = '') => request.get('/live/agg/channels', { params: { group } }),
  refresh: (fetchSources = true) =>
    request.post('/live/agg/refresh', null, {
      params: { fetch_sources: fetchSources },
      timeout: 300000,
    }),
  probe: (limit = 20, routesPerChannel = 12) =>
    request.post('/live/agg/probe', null, {
      params: { limit, routes_per_channel: routesPerChannel },
      timeout: 300000,
    }),
  sources: () => request.get('/live/agg/sources'),
}
