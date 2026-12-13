import { nodePosition } from '../../data/wuhanScenicCards'
import { sanitizeBookingLinks } from '../../data/tripEdits'

export const lodgingActions = {
  addHotelToDay(dayIndex, hotel) {
    const targetDay = (this.currentTrip.days || []).find((d) => d.dayIndex === dayIndex)
    if (!targetDay || !hotel || !nodePosition(hotel)) return { added: false, reason: 'invalid' }
    const exists = (targetDay.lodgings || []).some(
      (n) => n.nodeType === 'HOTEL' && ((hotel.poiId && n.poiId === hotel.poiId) || n.name === hotel.name)
    )
    if (exists) return { duplicate: true, dayIndex }

    const descParts = [
      hotel.distanceText ? `距附近景点约 ${hotel.distanceText}` : '',
      hotel.rating ? `评分 ★ ${hotel.rating}` : '',
      hotel.tel ? `电话：${hotel.tel}` : '',
      hotel.address ? `地址：${hotel.address}` : '',
    ].filter(Boolean)

    const hotelNode = {
      sortOrder: (targetDay.nodes?.length || 0) + 1,
      nodeType: 'HOTEL',
      mealSlot: 'NONE',
      poiId: String(hotel.poiId || ''),
      name: String(hotel.name),
      zoneCode: targetDay.nodes?.[0]?.zoneCode || '',
      address: String(hotel.address || ''),
      location: { lng: hotel.location.lng, lat: hotel.location.lat },
      startTime: '20:30',
      requestedStartTime: null,
      visitDurationMin: 30,
      ticketPrice: null,
      estimatedCost: hotel.cost ?? hotel.estimatedCost ?? null,
      rooms: null,
      poiFacts: { ticket: { status: 'not_applicable' } },
      guideText: descParts.join(' · '),
      navUri: String(hotel.navUri || ''),
      bookingLinks: sanitizeBookingLinks([
        { platform: '携程', url: hotel.ctripUrl },
        { platform: '美团', url: hotel.meituanUrl },
      ]),
      nextRoute: null,
    }
    targetDay.lodgings = [...(targetDay.lodgings || []), hotelNode]
    this.isDirty = true
    this.recomputeBudget()
    return { duplicate: false, added: true, node: hotelNode, dayIndex }
  },
  removeLodging(dayIndex, index) {
    const day = this.currentTrip.days.find((item) => item.dayIndex === dayIndex)
    if (!day?.lodgings?.[index]) return
    day.lodgings = day.lodgings.filter((_, i) => i !== index)
    this.isDirty = true
    this.recomputeBudget()
  },
  updateLodgingPrice(dayIndex, index, value) {
    const day = this.currentTrip.days.find((item) => item.dayIndex === dayIndex)
    const lodging = day?.lodgings?.[index]
    if (!lodging) return false
    const raw = String(value ?? '').trim()
    if (raw && !/^\d{1,8}(?:\.\d{1,2})?$/.test(raw)) return false
    const price = raw ? Number(raw) : null
    if (lodging.estimatedCost !== price) {
      lodging.estimatedCost = price
      this.isDirty = true
      this.recomputeBudget()
    }
    return true
  },
  updateLodgingRooms(dayIndex, index, value) {
    const lodging = this.currentTrip.days.find(day => day.dayIndex === dayIndex)?.lodgings?.[index]
    const raw = String(value ?? '').trim()
    const rooms = raw ? Number(raw) : null
    if (!lodging || (raw && (!/^\d{1,2}$/.test(raw) || rooms < 1 || rooms > 30))) return false
    if (lodging.rooms !== rooms) {
      lodging.rooms = rooms
      this.isDirty = true
      this.recomputeBudget()
    }
    return true
  },
}
