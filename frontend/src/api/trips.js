import http from './http'

const silent = { silentError: true }
const planning = { ...silent, timeout: 65000 }

export const tripApi = {
  catalog: () => http.get('/spatial/vector-map', silent),
  list: () => http.get('/trips', silent),
  detail: id => http.get(`/trips/${id}`, silent),
  remove: id => http.delete(`/trips/${id}`, silent),
  save: payload => http.post('/trips', payload, silent),
  orderStops: payload => http.post('/spatial/order-scenic-stops', payload, silent),
  generate: payload => http.post('/ai/generate-guide', payload, planning),
  fromTravelogue: payload => http.post('/ai/xiaohongshu-to-map', payload, planning),
  route: (payload, timeout) => http.post('/spatial/amap-route', payload, { ...silent, timeout }),
}
