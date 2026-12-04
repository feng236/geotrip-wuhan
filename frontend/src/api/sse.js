/**
 * 基于 fetch + ReadableStream 的 POST/JWT SSE 客户端（成员 D 负责）
 * 浏览器原生 EventSource 不支持携带 Authorization Header 与 JSON Request Body，
 * 故通过 ReadableStream 手工按 \n\n 切分事件帧并分别派发。
 */
export async function streamAgentChat(payload, handlers) {
  const token = localStorage.getItem('geotrip_token') || ''
  const response = await fetch('/api/ai/chat', {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: JSON.stringify(payload),
  })

  if (!response.ok || !response.body) {
    throw new Error(`SSE 连接失败: HTTP ${response.status}`)
  }

  const reader = response.body.getReader()
  const decoder = new TextDecoder('utf-8')
  let buffer = ''

  while (true) {
    const { value, done } = await reader.read()
    if (done) break

    buffer += decoder.decode(value, { stream: true })
    const frames = buffer.split('\n\n')
    buffer = frames.pop() || ''

    for (const frame of frames) {
      let eventType = 'message'
      let dataStr = ''
      for (const line of frame.split('\n')) {
        if (line.startsWith('event:')) {
          eventType = line.slice(6).trim()
        } else if (line.startsWith('data:')) {
          dataStr += line.slice(5).trim()
        }
      }
      if (!dataStr) continue
      const parsed = JSON.parse(dataStr)
      const handler = handlers?.[eventType]
      if (typeof handler === 'function') {
        handler(parsed)
      }
    }
  }
}
