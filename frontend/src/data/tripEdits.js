export function rebuildEditedDay(previous, next) {
  // A route belongs to an ordered pair, not to its departure node alone.
  const routeByPair = new Map(previous.slice(0, -1).map((from, i) => [from, {
    to: previous[i + 1],
    route: from.nextRoute,
  }]))
  return next.map((node, i) => {
    const remembered = routeByPair.get(node)
    return {
      ...node,
      sortOrder: i + 1,
      nextRoute: i < next.length - 1 && remembered?.to === next[i + 1] ? remembered.route || null : null,
    }
  })
}

export function chooseAutoExpandedCards(heights, freeHeight, manual) {
  let free = freeHeight
  heights.forEach((height, idx) => {
    if (manual[idx] === true) free -= height
  })
  const available = []
  for (const [idx, height] of heights.entries()) {
    if (manual[idx] != null || height === 0) continue
    if (height > free) break
    available.push(idx)
    free -= height
  }
  return available
}
