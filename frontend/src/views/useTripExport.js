import { reactive } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import http, { formatApiError } from '../api/http'
import { buildWuhanMapSvg } from '../map/vectorMap'
import { formatDayDate, formatTransitRoute, getTripOrigin } from '../domain/tripEdits'

export function useTripExport(tripStore, authStore) {
  const exportPreview = reactive({
    open: false,
    format: 'txt',
    title: '',
    content: '',
  })

  function downloadBlob(blob, filename) {
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = filename
    a.click()
    setTimeout(() => URL.revokeObjectURL(url), 1000)
  }

  async function handleExport(format) {
    if (!authStore.isDemoMode) {
      let tripId = tripStore.currentTrip.tripId
      if (!tripId || tripStore.isDirty) {
        const promptText = !tripId
          ? '当前行程尚未保存至数据库，是否先保存再导出最新文件？'
          : '当前行程有未保存的修改，继续导出前需要先保存最新版本，是否保存并导出？'
        try {
          await ElMessageBox.confirm(promptText, '保存后导出', {
            confirmButtonText: '保存并导出',
            cancelButtonText: '取消',
            type: 'info',
          })
          await tripStore.saveCurrentTrip()
          tripId = tripStore.currentTrip.tripId
        } catch (action) {
          if (action === 'cancel' || action === 'close') return
          ElMessage.error(formatApiError(action, '保存行程失败，无法导出'))
          return
        }
      }
      if (!tripId) {
        ElMessage.error('未获取到行程 ID，无法导出')
        return
      }
      try {
        const response = await http.get(`/trips/${tripId}/export`, {
          params: { format }, responseType: 'blob', silentError: true,
        })
        downloadBlob(response.data, `${tripStore.currentTrip.title || 'geotrip-wuhan'}.${format}`)
      } catch (error) {
        ElMessage.error(formatApiError(error, '导出行程失败'))
      }
      return
    }

    if (format === 'svg') {
      const raw = buildWuhanMapSvg(tripStore.currentTrip, { mode: 'vector' })
      const blob = new Blob([raw], { type: 'image/svg+xml;charset=utf-8' })
      downloadBlob(blob, `${tripStore.currentTrip.title || 'wuhan-route'}.svg`)
      ElMessage.success('已下载像素矢量图 (.svg)')
      return
    }

    const lines = []
    const csvCell = (val) => `"${String(val ?? '').replace(/\r?\n/g, ' ').replaceAll('"', '""')}"`
    if (format === 'xlsx') {
      lines.push('天数,日期,序号,时间,景点名称,门票(元),游览时长(分),攻略建议')
      ;(tripStore.currentTrip.days || []).forEach((d) => {
        const dateStr = formatDayDate(tripStore.currentTrip.startDate, d.dayIndex)?.full || ''
        ;(d.nodes || []).forEach((n, idx) => {
          lines.push([
            `Day ${d.dayIndex}`,
            csvCell(dateStr),
            idx + 1,
            n.startTime || '09:00',
            csvCell(n.name),
            n.ticketPrice || 0,
            n.visitDurationMin || 90,
            csvCell(n.guideText || ''),
          ].join(','))
        })
      })
      exportPreview.format = 'csv'
      exportPreview.title = '行程表导出预览（可直接下载为 CSV / 表格）'
    } else {
      lines.push(`=== ${tripStore.currentTrip.title} ===`)
      if (tripStore.currentTrip.startDate) lines.push(`出发日期：${tripStore.currentTrip.startDate}`)
      lines.push(tripStore.currentTrip.summaryText || '')
      lines.push('')
      ;(tripStore.currentTrip.days || []).forEach((d) => {
        const dInfo = formatDayDate(d.date || tripStore.currentTrip.startDate, d.dayIndex)
        const dateSuffix = dInfo ? ` (${dInfo.full})` : ''
        lines.push(`--- Day ${d.dayIndex}${dateSuffix}: ${d.zoneSummary} (${d.dayTitle || ''}) ---`)
        const origin = d.dayIndex === 1 ? getTripOrigin(tripStore.currentTrip) : null
        if (origin) {
          const leg = d.originRoute
          const transit = formatTransitRoute(leg)
          const legDesc = leg
            ? `前往第 1 站约 ${leg.durationMin} 分钟${leg.estimatedCost != null ? `，交通费 ${leg.estimatedCost} 元` : '，交通费待重算'}${transit?.linesText ? `（${transit.linesText}）` : ''}`
            : '首段接驳待重算'
          lines.push(`0. [起点出发 ${origin.departureTime || '08:00'}] ${origin.name}（${legDesc}）`)
        }
        ;(d.nodes || []).forEach((n, idx) => {
          lines.push(`${idx + 1}. [${n.startTime}] ${n.name} | 门票 ${n.ticketPrice || 0}元 | 时长 ${n.visitDurationMin || 90}分`)
          lines.push(`   攻略：${n.guideText || ''}`)
        })
      })
      exportPreview.format = 'txt'
      exportPreview.title = '武汉攻略文本导出预览 (.txt)'
    }
    exportPreview.content = lines.join('\n')
    exportPreview.open = true
  }

  function downloadLocalFile() {
    const isCsv = exportPreview.format === 'csv'
    const content = isCsv ? `\uFEFF${exportPreview.content}` : exportPreview.content
    const mime = isCsv ? 'text/csv;charset=utf-8' : 'text/plain;charset=utf-8'
    const blob = new Blob([content], { type: mime })
    downloadBlob(blob, `${tripStore.currentTrip.title || 'geotrip-wuhan'}.${exportPreview.format}`)
    exportPreview.open = false
    ElMessage.success(`已导出 .${exportPreview.format} 文件`)
  }

  return {
    exportPreview, handleExport, downloadLocalFile,
  }
}
