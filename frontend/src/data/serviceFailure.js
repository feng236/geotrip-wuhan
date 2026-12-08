const MODEL_REASONS = {
  LLM_RATE_LIMIT: '模型服务限流或额度不足',
  LLM_AUTH: '模型服务鉴权失败',
  LLM_NETWORK: '后端无法连接模型服务',
  LLM_TIMEOUT: '模型服务响应超时',
  LLM_NOT_CONFIGURED: '未配置模型服务',
  LLM_INVALID_RESPONSE: '模型结果未通过校验',
  LLM_SERVICE_UNAVAILABLE: '模型服务暂不可用',
}

export function modelFallbackMessage(code) {
  return `${MODEL_REASONS[code] || 'AI 直接排程不可用'}，已改用空间算法。可回到 AI 页用原输入重试。`
}

export function mapLoadMessage(error, online = true) {
  if (!online) return '浏览器已离线，联网后可重试高德底图'
  const status = String(error?.status ?? error?.statusCode ?? '')
  const diagnostic = [error?.message, error?.info, error?.code, typeof error === 'string' && error]
    .filter(Boolean).join(' ')
  if (status === '429' || /too many requests|over.query|quota|请求限流|配额/i.test(diagnostic)) {
    return '高德底图请求限流或额度不足，请稍后重试'
  }
  if (['401', '403'].includes(status) || /invalid.{0,24}key|invalid.{0,24}signature|unauthorized|forbidden|鉴权|域名.*(?:未授权|不在白名单)|密钥.*(?:无效|错误)/i.test(diagnostic)) {
    return '高德底图鉴权失败，请检查浏览器 Key、安全密钥和域名限制'
  }
  if (/timeout|timed out|超时/i.test(diagnostic)) return '高德底图加载超时，可尝试重新加载'
  return '高德底图未加载成功，请检查网络与地图配置后重试'
}
