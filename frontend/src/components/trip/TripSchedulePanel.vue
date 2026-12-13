<template>
  <div class="schedule-shell">
    <details class="summary-strip px-card-sm" aria-label="行程费用">
      <summary class="budget-overview">
        <span>{{ budget.budgetSource === 'legacy_nodes' ? '旧档记录总额' : budget.isCostComplete === false ? '已知费用' : '预计花费' }}</span>
        <strong>¥{{ budget.estimatedTotalCost || 0 }}</strong>
        <span v-if="budget.isOverBudget" class="budget-warning">超预算 ¥{{ budget.overBudgetAmount ?? Math.round(budget.estimatedTotalCost - budget.totalBudget) }}</span>
        <span v-else class="budget-limit">预算 ¥{{ budget.totalBudget ?? 2000 }}</span>
        <span class="budget-toggle">
          <span class="show-budget">费用明细</span>
          <span class="hide-budget">收起明细</span>
        </span>
      </summary>

      <div class="budget-top-row">
        <div class="budget-calc-controls">
          <label class="calc-pill" title="修改预算上限">
            <span>预算上限</span>
            <input
              type="number"
              min="0"
              max="99999999"
              step="50"
              :value="budget.totalBudget ?? 2000"
              aria-label="预算上限"
              @change="onBudgetLimitChange($event.target.value)"
            />
            <span>元</span>
          </label>
          <label class="calc-pill" title="修改出行人数实时重算">
            <span>出行人数</span>
            <input
              type="number"
              min="1"
              max="30"
              step="1"
              :value="budget.people ?? 1"
              aria-label="出行人数"
              @change="onPeopleCountChange($event.target.value)"
            />
            <span>人</span>
          </label>
          <label class="calc-pill" title="修改住宿晚数实时重算">
            <span>住宿</span>
            <input
              type="number"
              min="0"
              max="30"
              step="1"
              :value="displayedHotelNights"
              aria-label="住宿晚数"
              @change="onHotelNightsChange($event.target.value)"
            />
            <span>晚</span>
          </label>
        </div>
      </div>

      <div class="budget-chips-row">
        <span v-if="budget.budgetBasis === 'per_person' && budget.perPersonBudget != null" class="cost-chip per-person-chip">
          人均 ¥{{ budget.perPersonBudget }}
        </span>
        <span class="cost-chip" title="游览分项包括已知门票和点位参考消费，不代表所有金额是门票">
          游览 ¥{{ budget.breakdown?.scenic || 0 }}
        </span>
        <span class="cost-chip">餐饮 ¥{{ budget.breakdown?.food || 0 }}</span>
        <span v-if="budget.budgetIncludesHotel === false || budget.hotelCostOutsideBudget" class="cost-chip">
          住宿另计 ¥{{ budget.hotelCostOutsideBudget || 0 }}
        </span>
        <span v-else class="cost-chip">住宿 ¥{{ budget.breakdown?.hotel || 0 }}</span>
        <span class="cost-chip">交通 ¥{{ budget.breakdown?.transport || 0 }}</span>
      </div>

      <div
        v-if="budget.isOverBudget || budget.missingTransportLegs || budget.unknownCostPlaces?.length"
        class="budget-alerts"
      >
        <span v-if="budget.isOverBudget" class="alert-badge warn">
          超预算 ¥{{ budget.overBudgetAmount ?? Math.round((budget.estimatedTotalCost - budget.totalBudget) * 100) / 100 }}（可减少收费站或提高上限）
        </span>
        <span v-if="budget.missingTransportLegs" class="cost-explanation">总额未含 {{ budget.missingTransportLegs }} 段交通费</span>
        <details v-if="budget.unknownCostPlaces?.length" class="cost-explanation">
          <summary>{{ budget.unknownCostPlaces.length }} 处地点的费用待确认</summary>
          <ul><li v-for="place in budget.unknownCostPlaces" :key="place">{{ place }}</li></ul>
        </details>
      </div>

      <details v-if="budget.legacyBudgetOrigin" class="planning-notes legacy-budget-note">
        <summary>查看旧档费用来源</summary>
        <ul>
          <li>原存档总额 {{ budget.legacyBudgetOrigin.recordedTotal }} 元，从原节点和路段还原的分项合计 {{ budget.legacyBudgetOrigin.recoveredSubtotal }} 元。</li>
          <li v-if="budget.legacyBudgetOrigin.unmatchedAmount > 0">还有 {{ budget.legacyBudgetOrigin.unmatchedAmount }} 元无法归入原分项，不把差额补到任意类别。</li>
          <li v-if="budget.legacyBudgetOrigin.unmatchedAmount < 0">原分项合计比原存档总额多 {{ -budget.legacyBudgetOrigin.unmatchedAmount }} 元，两项原值均保留。</li>
          <li v-if="budget.legacyBudgetOrigin.peopleUnknown">
            原出行人数未记录。新交通估算不会更改旧档金额。
            <label>本次交通估算人数 <input v-model.number="legacyRoutePeople" type="number" min="1" max="30" step="1" /></label>
          </li>
          <li>旧记录中未注明的零价不代表免费。可以点击「高德重算路线」取得新版交通费估算。</li>
        </ul>
      </details>
      <details v-if="planningNotes.length" class="planning-notes">
        <summary>查看待确认事项（{{ planningNotes.length }}）</summary>
        <ul><li v-for="note in planningNotes" :key="note">{{ note }}</li></ul>
      </details>
      <div class="budget-track">
        <div
          class="budget-fill"
          :style="{
            width: `${Math.min(100, Math.round(((budget.estimatedTotalCost || 0) / Math.max(1, budget.totalBudget ?? 2000)) * 100))}%`,
            backgroundColor: budget.isOverBudget ? '#FF8A3D' : '#2EB886',
          }"
        ></div>
      </div>
    </details>

    <div class="day-nav-header">
      <div class="day-pills-row" role="group" aria-label="选择行程日期，可横向滑动">
        <button
          v-for="(day, idx) in daysList"
          :key="day.dayIndex"
          type="button"
          class="day-tab-pill"
          :aria-pressed="idx === currentSlot"
          :class="{ active: idx === currentSlot }"
          :style="
            idx === currentSlot
              ? { backgroundColor: day.dayColor || DAY_PALETTE[idx % DAY_PALETTE.length], color: '#10223F' }
              : {}
          "
          @click="jumpToSlot(idx)"
        >
          <span class="day-number">第 {{ day.dayIndex }} 天</span>
          <span class="tab-zone">{{ day.zoneSummary?.replace('片区', '') || `第${day.dayIndex}天` }}</span>
          <span v-if="dayDateInfo(day.dayIndex)" class="tab-date">{{ dayDateInfo(day.dayIndex).label }}</span>
        </button>
      </div>

      <div class="day-title-row">
        <div class="day-title-left">
          <div ref="eyebrowRef" class="day-eyebrow">
            DAY 0{{ activeDay.dayIndex }} / 0{{ daysList.length }}<template v-if="activeDayDate"> · {{ activeDayDate.full }}</template> · {{ activeDay.zoneSummary || '武汉城区' }}
          </div>
          <h3 ref="titleRef" class="day-heading">
            {{ activeDay.dayTitle || `第 ${activeDay.dayIndex} 天漫游行程` }}
          </h3>
        </div>
        <button
          v-if="dayWeatherChip"
          type="button"
          class="day-weather-pill"
          :class="{
            'is-rainy': dayWeatherChip.rainy,
            'is-open': rainPanelOpen,
            'is-stale': dayWeatherChip.stale,
          }"
          :title="dayWeatherChip.tip"
          @click="toggleRainPanel"
        >
          <span class="dw-icon" aria-hidden="true">{{ dayWeatherChip.icon }}</span>
          <span class="dw-text">{{ dayWeatherChip.text }}</span>
          <em v-if="dayWeatherChip.temp" class="dw-temp">{{ dayWeatherChip.temp }}</em>
          <span v-if="dayWeatherChip.rainy" class="dw-badge">雨天替补</span>
        </button>
        <div class="route-controls">
          <label class="date-inline-picker" title="设置出发日期自动推算每天日期与星期">
            <span class="date-prefix">出发</span>
            <input
              type="date"
              class="date-input"
              :value="tripStore.currentTrip.startDate || ''"
              aria-label="设置出发日期"
              @change="onStartDateChange($event.target.value)"
            />
          </label>
          <select v-model="recalcMode" aria-label="高德重算出行方式" class="route-select">
            <option value="transit">公交/地铁</option>
            <option value="driving">驾车/打车</option>
            <option value="walking">步行</option>
          </select>
          <button
            type="button"
            class="px-pill-btn px-pill-white recalc-btn"
            :disabled="tripStore.loading"
            @click="onRecalcDay(activeDay.dayIndex)"
          >高德重算路线</button>
        </div>
      </div>
    </div>

    <div v-if="rainPanelOpen" class="day-rain-panel">
      <div class="drp-head">
        <strong>武汉天气 &amp; 室内替补</strong>
        <span class="drp-hint">{{ rainHint }}</span>
        <button
          type="button"
          class="px-pill-btn px-pill-white drp-refresh"
          :disabled="weatherLoading"
          @click="refreshDayWeather"
        >{{ weatherLoading ? '刷新中…' : '刷新天气' }}</button>
        <button type="button" class="drp-close" aria-label="关闭" @click="rainPanelOpen = false">×</button>
      </div>
      <div v-if="forecastCasts.length" class="drp-forecast-strip" aria-label="武汉未来天气预报">
        <div
          v-for="cast in forecastCasts"
          :key="cast.date"
          class="drp-cast-card"
          :class="{
            'is-active': cast.date === activeDayIso,
            'is-rainy': isRainyCast(cast),
          }"
        >
          <span class="drp-cast-date">{{ cast.shortDate }} {{ cast.weekLabel }}</span>
          <strong class="drp-cast-main">
            <span aria-hidden="true">{{ cast.icon }}</span> {{ cast.dayWeather || '—' }}
          </strong>
          <span class="drp-cast-temp">{{ cast.tempText }}</span>
          <span v-if="cast.windText" class="drp-cast-wind">{{ cast.windText }}</span>
        </div>
      </div>
      <p v-else-if="dayWeatherChip?.unavailable" class="drp-empty drp-weather-warn">
        {{ weatherError || '暂未获取到实时天气，请确认后端服务已启动并在根目录 .env 配置高德 Web 服务 Key。' }}
      </p>
      <div v-if="indoorLoading" class="drp-empty">正在检索同片区室内景点…</div>
      <ul v-else-if="indoorItems.length" class="drp-list">
        <li v-for="it in indoorItems" :key="it.poiId">
          <div class="drp-item-main">
            <strong>{{ it.name }}</strong>
            <span class="drp-meta">
              {{ it.distance }}m · 评分 {{ it.rating ?? '—' }} ·
              {{ it.cost == null ? '票价待核实' : Number(it.cost) === 0 ? '免费' : `约 ¥${it.cost}` }}
            </span>
          </div>
          <button type="button" class="px-pill-btn px-pill-yellow drp-add" @click="addIndoorItem(it)">
            + 加入
          </button>
        </li>
      </ul>
      <p v-else class="drp-empty">
        {{ activeRainAnchor ? '同片区暂无可替换的室内景点' : '当天还没有可作锚点的景点，先添加一个景点再试' }}
      </p>
    </div>

    <div v-if="activeDay.mealBreaks?.length" class="meal-breaks">
      <span v-for="meal in activeDay.mealBreaks" :key="meal.startTime" class="meal-chip">
        {{ meal.startTime }} {{ meal.label }} · {{ meal.durationMin }} 分钟
      </span>
    </div>
    <div v-if="activeDay.nodes?.length || dayAvailableWindow" class="day-time-summary">
      <span v-if="dayAvailableWindow" class="day-window-chip">{{ dayAvailableWindow }}</span>
      <template v-if="activeDay.nodes?.length">
        <span>各站共停留 {{ dayTime.visit }} 分钟</span>
        <span v-if="dayTime.missing && !dayTime.travel">交通耗时待计算</span>
        <span v-else>交通约 {{ dayTime.travel }} 分钟<span v-if="dayTime.missing">（不含未算路段）</span></span>
        <span v-if="dayTime.meals">另预留餐歇 {{ dayTime.meals }} 分钟</span>
      </template>
      <button
        type="button"
        class="inline-add-point-btn"
        @click="mapStore.openAddPlacePanel(true)"
      >+ 起点/交通站</button>
      <details v-if="dayIssues.length">
        <summary>查看时间冲突</summary>
        <ul>
          <li v-for="issue in dayIssues" :key="issue.node">
            {{ issue.node }} · {{ issue.reason }}
            <span v-if="issue.scheduledStartTime">（{{ issue.requestedStartTime }} → {{ issue.scheduledStartTime }}）</span>
          </li>
        </ul>
      </details>
    </div>

    <div class="deck-stage">
      <div ref="deckScrollRef" class="deck-scroll-wrap px-scroll">
        <section v-if="activeDay.transitReferences?.length" class="day-stations" aria-label="当天交通站">
          <strong>当天交通站</strong>
          <ul>
            <li v-for="(station, index) in activeDay.transitReferences" :key="station.poiId || station.name">
              <button type="button" class="station-link" @click="mapStore.focusStation(station)">{{ station.name }}</button>
              <a v-if="station.navUri" :href="station.navUri" target="_blank" rel="noopener">导航</a>
              <button type="button" @click="tripStore.removeTransitReference(activeDay.dayIndex, index)">移除</button>
            </li>
          </ul>
        </section>
        <div :key="dayAnimKey" class="deck-list">

          <div v-if="activeDay.dayIndex === 1 && tripOrigin" class="origin-route-card">
            <div class="origin-card-top">
              <div class="origin-title-wrap">
                <span class="origin-pill">📌 起点</span>
                <strong class="origin-card-name">{{ tripOrigin.name }}</strong>
                <span class="mini-chip">{{ tripOrigin.departureTime || '08:00' }} 出发</span>
              </div>
              <div class="origin-top-actions">
                <a
                  v-if="originNavUri"
                  :href="originNavUri"
                  target="_blank"
                  rel="noopener"
                  class="origin-nav-link"
                >导航 ↗</a>
                <button type="button" class="card-control remove-control" @click="onClearOrigin">
                  移除起点
                </button>
              </div>
            </div>

            <div v-if="activeDay.nodes?.length" class="origin-leg-body">
              <template v-if="activeDay.originRoute">
                <div class="origin-leg-line">
                  <span class="origin-leg-summary" :title="activeDay.originRoute.costNote">
                    ↓ 前往第 1 站「{{ activeDay.nodes[0].name }}」约 {{ activeDay.originRoute.durationMin }} 分钟<template v-if="originDistanceText"> · {{ originDistanceText }}</template>
                    <template v-if="activeDay.originRoute.costStatus === 'free'"> · 交通 0 元</template>
                    <template v-else-if="activeDay.originRoute.estimatedCost != null"> · {{ activeDay.originRoute.costStatus === 'provider_estimate' ? '方案参考价' : '估算交通费' }} {{ activeDay.originRoute.estimatedCost }} 元</template>
                    <template v-else> · 交通费待重算</template>
                  </span>
                  <span class="origin-source-tag">{{ originSourceLabel(activeDay.originRoute) }}</span>
                </div>
                <span v-if="transitBadge(activeDay.originRoute)" class="subway-chip">
                  <strong v-if="transitBadge(activeDay.originRoute).linesText">🚇 {{ transitBadge(activeDay.originRoute).linesText }}</strong>
                  <span v-if="transitBadge(activeDay.originRoute).walkText"> · {{ transitBadge(activeDay.originRoute).walkText }}</span>
                  <span v-if="transitBadge(activeDay.originRoute).fareText"> · {{ transitBadge(activeDay.originRoute).fareText }}</span>
                </span>
              </template>
              <div v-else class="origin-recalc-row">
                <span class="origin-stale-warn">出发地到第一站的路线待更新</span>
                <button
                  type="button"
                  class="px-pill-btn px-pill-sky origin-recalc-btn"
                  :disabled="tripStore.loading"
                  @click="onRecalcDay(1)"
                >重算接驳</button>
              </div>
            </div>
            <div v-else class="origin-leg-empty">
              首日暂未添加站点，添加景点后将自动计算起点接驳路线
            </div>
          </div>

          <template
            v-for="(node, idx) in activeDay.nodes || []"
            :key="`${activeDay.dayIndex}-${node.name}-${idx}`"
          >
          <div
            :ref="(el) => setCardRef(el, idx)"
            :draggable="editingIdx !== idx"
            class="spot-card"
            :class="{
              'is-expanded': isExpanded(idx),
              'is-selected': tripStore.selectedKey === `${activeDay.dayIndex}-${idx + 1}`,
              'is-dragging': draggingIdx === idx,
              'is-drop-target': dropTargetIdx === idx && draggingIdx !== null && draggingIdx !== idx,
              'type-origin': node.nodeType === 'ORIGIN',
              'type-transit': node.nodeType === 'TRANSIT' || node.nodeType === 'DESTINATION',
              'type-custom': node.nodeType === 'CUSTOM',
              'type-hotel': node.nodeType === 'HOTEL',
            }"
            :style="{
              animationDelay: `${idx * 45}ms`,
            }"
            @click="focusNode(activeDay.dayIndex, idx + 1, node)"
            @dragstart="onDragStart($event, idx)"
            @dragenter.prevent="onDragEnter(idx)"
            @dragover.prevent="onDragOver(idx)"
            @dragleave="onDragLeave($event, idx)"
            @drop.prevent="onDrop(idx)"
            @dragend="onDragEnd"
          >

            <div class="spot-head">
              <div class="spot-head-left">
                <span
                  class="spot-num px-mono"
                  :style="{
                    backgroundColor: numBadgeBg(node),
                    color: numBadgeFg(node),
                  }"
                >
                  {{ idx + 1 }}
                </span>
                <button
                  type="button"
                  class="spot-title"
                  :aria-expanded="isExpanded(idx)"
                  @click.stop="openNodeDetails(idx, node)"
                >{{ node.name }}</button>
              </div>

              <div class="spot-head-right">
                <span class="mini-chip">{{ node.startTime || '时间待调整' }}</span>
                <span v-if="node.mealSlot === 'BREAKFAST' || node.nodeType === 'BREAKFAST'" class="mini-chip">早餐</span>
                <span v-else-if="node.mealSlot === 'LUNCH'" class="mini-chip">午餐</span>
                <span v-else-if="node.nodeType === 'ORIGIN'" class="mini-chip origin-chip">出发点</span>
                <span v-else-if="node.nodeType === 'TRANSIT'" class="mini-chip transit-chip-tag">交通站</span>
                <span v-else-if="node.nodeType === 'DESTINATION'" class="mini-chip transit-chip-tag">返程终点</span>
                <span v-else-if="node.nodeType === 'CUSTOM'" class="mini-chip custom-chip">自定义</span>
                <span v-else-if="node.nodeType === 'HOTEL'" class="mini-chip hotel-chip">住宿</span>
                <span
                  v-if="showFeeChip(node)"
                  class="mini-chip fee"
                >{{ cardFeeText(node) }}</span>
                <span v-if="node.nodeType !== 'DESTINATION'" class="duration-chip">{{ node.visitDurationMin ?? 90 }} 分钟</span>
                <span class="card-controls-group">
                  <button
                    type="button"
                    class="card-control edit-control"
                    :aria-expanded="editingIdx === idx"
                    :aria-label="`编辑 ${node.name}`"
                    draggable="false"
                    @click.stop="toggleEditNode(idx, node)"
                  >{{ editingIdx === idx ? '取消' : '编辑' }}</button>
                  <button
                    type="button"
                    class="card-control"
                    :aria-expanded="isExpanded(idx)"
                    :aria-label="`切换 ${node.name} 详情`"
                    @click.stop="toggleDetails(idx)"
                  >{{ isExpanded(idx) ? '收起' : '详情' }}</button>
                  <button
                    type="button"
                    class="card-control remove-control"
                    :aria-label="`移除 ${node.name}`"
                    draggable="false"
                    @click.stop="removeNodeAt(idx)"
                  >移除</button>
                  <span
                    v-if="dropTargetIdx === idx && draggingIdx !== null && draggingIdx !== idx"
                    class="swap-hint-pill"
                  >
                    松手交换 ⇄
                  </span>
                  <span v-else class="drag-grip" title="按住左键拖动交换顺序">⋮⋮</span>
                </span>
              </div>
            </div>

            <div class="spot-details-grid">
              <div class="spot-details-inner" :inert="!isExpanded(idx)">

                <div v-if="editingIdx === idx" class="spot-edit-form" @click.stop>
                  <div class="edit-grid">
                    <label class="span-2">
                      <span>地点名称</span>
                      <input v-model="editForm.name" type="text" maxlength="120" placeholder="输入景点或店名" />
                    </label>
                    <label>
                      <span>开始时间</span>
                      <input v-model="editForm.startTime" type="time" />
                    </label>
                    <label>
                      <span>停留时长（分钟）</span>
                      <input v-model.number="editForm.visitDurationMin" type="number" min="5" max="720" step="5" />
                    </label>
                    <label>
                      <span>{{ costInputLabel(node) }}</span>
                      <input v-model="editForm.costInput" type="number" min="0" step="1" placeholder="留空待核实" />
                    </label>
                    <label>
                      <span>特色菜 / 推荐点</span>
                      <input v-model="editForm.specialtyDishes" type="text" maxlength="200" placeholder="如：鲜鱼糊汤粉、豆皮" />
                    </label>
                    <label>
                      <span>官网链接</span>
                      <input v-model="editForm.officialUrl" type="url" placeholder="https://..." />
                    </label>
                    <label>
                      <span>微信小程序名</span>
                      <input v-model="editForm.miniProgramName" type="text" maxlength="80" placeholder="如：黄鹤楼官方购票" />
                    </label>
                    <label class="span-2">
                      <span>攻略备注</span>
                      <textarea v-model="editForm.guideText" rows="2" maxlength="500" placeholder="入园建议、排队贴士等"></textarea>
                    </label>
                  </div>
                  <div class="edit-form-actions">
                    <button type="button" class="px-pill-btn px-pill-sky edit-save-btn" @click="saveNodeEdit(idx, node)">
                      保存修改
                    </button>
                    <button type="button" class="px-pill-btn px-pill-white edit-cancel-btn" @click="cancelEditNode">
                      取消
                    </button>
                  </div>
                </div>

                <template v-else>
                  <div v-if="node.specialtyDishes" class="specialty-tag">
                    特色推荐：{{ node.specialtyDishes }}
                  </div>

                  <p v-if="node.guideText" class="spot-guide">{{ node.guideText }}</p>

                  <div class="spot-actions-row" @click.stop>
                    <div class="spot-links">
                      <a
                        v-if="node.navUri"
                        :href="node.navUri"
                        target="_blank"
                        rel="noopener"
                        draggable="false"
                      >
                        高德直连导航 ↗
                      </a>
                      <a
                        v-for="lnk in nodeLinks(node)"
                        :key="`${lnk.platform}-${lnk.url}`"
                        :href="lnk.url"
                        target="_blank"
                        rel="noopener"
                        draggable="false"
                      >
                        {{ lnk.platform }} ↗
                      </a>
                      <button
                        v-if="node.miniProgramName"
                        type="button"
                        class="mini-prog-btn"
                        draggable="false"
                        @click="copyMiniProgram(node.miniProgramName)"
                      >
                        小程序：{{ node.miniProgramName }}（复制）
                      </button>
                    </div>
                    <div class="nearby-card-triggers">
                      <button
                        v-if="node.nodeType !== 'HOTEL'"
                        type="button"
                        class="nearby-hotel-trigger"
                        draggable="false"
                        @click="openNearbyFromCard(activeDay.dayIndex, idx + 1, node, 'hotel')"
                      >
                        🏨 1km酒店
                      </button>
                      <button
                        type="button"
                        class="nearby-transit-trigger"
                        draggable="false"
                        @click="openNearbyFromCard(activeDay.dayIndex, idx + 1, node, 'transit')"
                      >
                        🚇 地铁站
                      </button>
                    </div>
                  </div>
                </template>
              </div>
            </div>
          </div>

          <details v-if="activeDay.nodes[idx + 1]" class="travel-connector">
            <summary>
              <span>{{ node.name }} → {{ activeDay.nodes[idx + 1].name }}</span>
              <span v-if="hasTravelTime(node.nextRoute)">{{ routeModeLabel(node.nextRoute.mode) }} · {{ node.nextRoute.source === 'amap' ? '约' : '估算' }} {{ node.nextRoute.durationMin }} 分钟</span>
              <span v-else>查看交通</span>
            </summary>
            <section v-if="ridesFor(node.nextRoute).length" class="ride-plan" aria-label="乘车安排" @click.stop>
              <div class="ride-heading">
                <strong>前往 {{ activeDay.nodes[idx + 1]?.name }}</strong>
                <span>约 {{ node.nextRoute.durationMin }} 分钟<span v-if="node.nextRoute.estimatedCost != null"> · 参考 ¥{{ node.nextRoute.estimatedCost }}</span></span>
              </div>
              <div v-for="(ride, index) in ridesFor(node.nextRoute)" :key="index" class="ride-step">
                <span>
                  <button v-if="stationPoint(ride.board, ride.boardLocation)" type="button" class="station-link" @click="showStation(ride.board, ride.boardLocation)">{{ ride.board }}上车</button>
                  <template v-else>{{ ride.board }}上车</template>
                  <a v-if="stationNav(ride.board, ride.boardLocation)" :href="stationNav(ride.board, ride.boardLocation)" target="_blank" rel="noopener">导航</a>
                </span>
                <span class="ride-line">{{ ride.line }}<small v-if="ride.direction">往{{ ride.direction }}方向</small></span>
                <span>
                  <button v-if="stationPoint(ride.alight, ride.alightLocation)" type="button" class="station-link" @click="showStation(ride.alight, ride.alightLocation)">{{ ride.alight }}下车</button>
                  <template v-else>{{ ride.alight }}下车</template>
                  <a v-if="stationNav(ride.alight, ride.alightLocation)" :href="stationNav(ride.alight, ride.alightLocation)" target="_blank" rel="noopener">导航</a>
                </span>
              </div>
            </section>
            <div v-else-if="activeDay.nodes[idx + 1]" class="leg-overview" @click.stop>
              <span>前往 {{ activeDay.nodes[idx + 1].name }}</span>
              <span v-if="hasTravelTime(node.nextRoute)">{{ routeModeLabel(node.nextRoute.mode) }}{{ node.nextRoute.source === 'amap' ? '约' : '估算' }} {{ node.nextRoute.durationMin }} 分钟</span>
            </div>
            <div v-if="activeDay.nodes[idx + 1]" class="leg-options" @click.stop>
              <p v-if="node.nextRoute?.viaStation">经 {{ node.nextRoute.viaStation.name }}</p>
              <p v-if="node.nextRoute?.userLine">自定线路：{{ node.nextRoute.userLine }}</p>
              <p v-if="node.nextRoute?.manualFare != null">已填交通费 ¥{{ node.nextRoute.manualFare }}</p>
              <form v-if="node.nextRoute?.source" class="leg-edit" @submit.prevent="saveLegDetails(activeDay.dayIndex, idx, $event)">
                <label>线路备注 <input name="line" maxlength="100" :value="node.nextRoute.userLine || ''" /></label>
                <label>整段费用（元） <input name="fare" inputmode="decimal" :value="node.nextRoute.manualFare ?? ''" placeholder="留空用查询结果" /></label>
                <button type="submit">保存交通设置</button>
              </form>
              <form v-if="activeDay.transitReferences?.length" class="leg-edit"
                @submit.prevent="useViaStation(activeDay, idx, $event)">
                <label>经指定交通站
                  <select name="station" required>
                    <option value="">选择当天交通站</option>
                    <option v-for="(station, stationIndex) in activeDay.transitReferences"
                      :key="station.poiId || station.name" :value="stationIndex">{{ station.name }}</option>
                  </select>
                </label>
                <button type="submit" :disabled="viaQuery">按指定站重算</button>
              </form>
              <button type="button" class="station-link" :aria-expanded="legSearch?.dayIndex === activeDay.dayIndex && legSearch?.index === idx"
                @click="openLegSearch(activeDay, idx)">{{ hasTravelTime(node.nextRoute) ? '比较交通方式' : '查交通路线' }}</button>
              <div v-if="legSearch?.dayIndex === activeDay.dayIndex && legSearch?.index === idx" class="leg-option-list" aria-live="polite">
                <span v-if="legSearch.loading">正在查这一段路线…</span>
                <template v-else>
                  <div v-for="option in legSearch.options" :key="option.mode">
                    <strong>{{ routeModeLabel(option.mode) }}</strong>
                    <span v-if="option.route">约 {{ option.route.durationMin }} 分钟<span v-if="option.route.estimatedCost != null"> · 参考 ¥{{ option.route.estimatedCost }}</span></span>
                    <span v-else>没有查到路线</span>
                    <button v-if="option.route" type="button" @click="chooseLeg(option.route)">使用这条路线</button>
                  </div>
                </template>
              </div>
            </div>

          </details>
          </template>

          <div v-if="!activeDay.nodes?.length" class="empty-day px-card-sm">
            <div>这一天还没有站点。可以在地图上添加地点，或到「规划行程」重新安排。</div>
            <button
              type="button"
              class="px-pill-btn px-pill-sky empty-add-btn"
              @click="mapStore.openAddPlacePanel(true)"
            >+ 添加点位 / 交通站</button>
          </div>
        </div>
      </div>

    </div>

  </div>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, reactive, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import { useTripStore } from '../../stores/tripStore'
import { useMapStore } from '../../stores/mapStore'
import { formatApiError } from '../../api/http'
import { isRainyCast } from '../../api/weather'
import { useDayWeather } from './useDayWeather'
import { useLegOptions } from './useLegOptions'
import {
  formatDayDate,
  sanitizeHttpUrl,
} from '../../domain/tripEdits'
import { ticketLabel } from '../../domain/poiFacts'
import { DAY_PALETTE, nodePosition } from '../../map/vectorMap'
import { NON_TICKET_NODE_TYPES } from '../../domain/places'

const tripStore = useTripStore()
const mapStore = useMapStore()

const daysList = computed(() => tripStore.currentTrip.days || [])
const budget = computed(() => tripStore.currentTrip.budgetSummary || {})
const displayedHotelNights = computed(() => {
  if (budget.value.hotelNights != null) return budget.value.hotelNights
  return Math.max((daysList.value.length || 1) - 1, 0)
})
const legacyRoutePeople = ref(1)
watch(() => tripStore.currentTrip.id, () => { legacyRoutePeople.value = Number(budget.value.people) || 1 })

const dayDateInfo = (dayIndex) => {
  const day = daysList.value.find((d) => d.dayIndex === dayIndex)
  if (day?.date) {
    const direct = formatDayDate(day.date, 1)
    if (direct) return direct
  }
  return formatDayDate(tripStore.currentTrip.startDate, dayIndex)
}
const activeDayDate = computed(() => dayDateInfo(activeDay.value?.dayIndex))

const isNonTicketNode = (node) => NON_TICKET_NODE_TYPES.includes(node?.nodeType)

function showFeeChip(node) {
  const t = String(node?.nodeType || '').toUpperCase()
  if (['ORIGIN', 'TRANSIT', 'DESTINATION'].includes(t)) return Number(node?.estimatedCost) > 0
  if (NON_TICKET_NODE_TYPES.includes(t)) return Number(node?.estimatedCost) > 0
  return true
}

function cardFeeText(node) {
  const t = String(node?.nodeType || '').toUpperCase()
  if (['ORIGIN', 'TRANSIT', 'DESTINATION'].includes(t) && Number(node?.estimatedCost) > 0) {
    return `衔接 ¥${node.estimatedCost}`
  }
  if (t === 'DESTINATION') return '返程终点'
  if (NON_TICKET_NODE_TYPES.includes(t)) return `参考消费 ¥${node.estimatedCost}`
  return ticketLabel(node, node.poiFacts || tripStore.catalogEntry(node)?.poiFacts)
}

function costInputLabel(node) {
  const t = String(node?.nodeType || '').toUpperCase()
  if (['ORIGIN', 'TRANSIT', 'DESTINATION'].includes(t)) return '交通衔接费（元，选填）'
  if (t === 'CUSTOM') return '参考消费（元，选填）'
  if (isNonTicketNode(node)) return '参考消费（元，留空待核实）'
  return '门票（元，0免费，留空待核实）'
}

function numBadgeBg(node) {
  const t = String(node?.nodeType || '').toUpperCase()
  if (t === 'ORIGIN') return '#2EB886'
  if (t === 'TRANSIT' || t === 'DESTINATION') return '#0EA5E9'
  if (t === 'CUSTOM') return '#F59E0B'
  if (t === 'HOTEL') return '#7C5CFC'
  return activeDay.value.dayColor || DAY_PALETTE[currentSlot.value % DAY_PALETTE.length]
}

function numBadgeFg(node) {
  const t = String(node?.nodeType || '').toUpperCase()
  return ['ORIGIN', 'TRANSIT', 'DESTINATION', 'HOTEL'].includes(t) ? '#FFFFFF' : '#10223F'
}

function openNearbyFromCard(dayIndex, order, node, category) {
  mapStore.nearbyCategory = category
  focusNode(dayIndex, order, node)
}

function nodeLinks(node) {
  const list = [...(node?.bookingLinks || [])]
  if (node?.officialUrl && !list.some((item) => item?.url === node.officialUrl || item?.platform === '官网')) {
    list.unshift({ platform: '官网', url: node.officialUrl })
  }
  return list
}

function onBudgetLimitChange(val) {
  const num = Number(val)
  if (!Number.isFinite(num) || num < 0) return
  tripStore.updateBudgetSettings({ totalBudget: num })
}

function onPeopleCountChange(val) {
  const num = Number(val)
  if (!Number.isFinite(num) || num < 1) return
  tripStore.updateBudgetSettings({ people: num })
}

function onHotelNightsChange(val) {
  if (val === '') {
    tripStore.updateBudgetSettings({ hotelNights: '' })
    return
  }
  const num = Number(val)
  if (!Number.isFinite(num) || num < 0) return
  tripStore.updateBudgetSettings({ hotelNights: num })
}

function onStartDateChange(val) {
  tripStore.setStartDate(val)
}

async function copyMiniProgram(name) {
  if (!name) return
  try {
    await navigator.clipboard?.writeText(name)
    ElMessage.success(`已复制小程序名称「${name}」，可在微信搜一搜打开`)
  } catch {
    ElMessage.info(`微信小程序：${name}`)
  }
}
const planningNotes = computed(() => {
  const trip = tripStore.currentTrip
  return [...new Set([
    ...(trip.unresolvedPlaces || []).map((item) => `${item.rawName || item.name} · ${item.reason}`),
    ...(trip.excludedActivities || []).map((item) => `《${item.name}》 · ${item.reason}（${item.endDate}）`),
    ...(trip.unverifiedActivities || []).map((item) => `《${item.name}》 · ${item.reason}`),
    ...(trip.transitHints || []).map((item) => `${item.name} · 原文交通线索，非游览站点`),
    ...(trip.warnings || []),
  ])]
})
const recalcMode = computed({
  get: () => activeDay.value.transportMode || tripStore.currentTrip.transportMode || 'transit',
  set: (mode) => { tripStore.setTransportMode(mode, activeDay.value.dayIndex) },
})

const currentSlot = ref(0)
const dayAnimKey = ref(0)
const expandedIdx = ref(0)
const editingIdx = ref(null)
const editForm = reactive({
  name: '',
  startTime: '09:00',
  visitDurationMin: 90,
  costInput: '',
  specialtyDishes: '',
  officialUrl: '',
  miniProgramName: '',
  guideText: '',
})
const draggingIdx = ref(null)
const dropTargetIdx = ref(null)

const deckScrollRef = ref(null)
const eyebrowRef = ref(null)
const titleRef = ref(null)
const cardRefs = new Map()

function setCardRef(el, idx) {
  if (el) cardRefs.set(idx, el)
  else cardRefs.delete(idx)
}

let titleTimer = null

const activeDay = computed(
  () => daysList.value[currentSlot.value] || daysList.value[0] || { dayIndex: 1, nodes: [] }
)

const {
  weatherLoading, weatherError, rainPanelOpen, indoorItems, indoorLoading,
  activeDayIso, forecastCasts, dayWeatherChip, activeRainAnchor, rainHint,
  refreshDayWeather, toggleRainPanel, addIndoorItem,
} = useDayWeather(tripStore, daysList, activeDay, activeDayDate)

const {
  transitBadge, tripOrigin, originNavUri, originDistanceText, originSourceLabel,
  onClearOrigin, ridesFor, hasTravelTime, routeModeLabel, legSearch, viaQuery,
  saveLegDetails, useViaStation, openLegSearch, chooseLeg, stationPoint, stationNav,
  showStation,
} = useLegOptions(tripStore, mapStore, activeDay)

function defaultExpandedIndex(dayIndex) {
  const targetDay = daysList.value.find((d) => d.dayIndex === dayIndex)
  const nodes = targetDay?.nodes || []
  if (!nodes.length) return null
  const match = String(tripStore.selectedKey || '').match(/^(\d+)-(\d+)$/)
  if (match && Number(match[1]) === dayIndex) {
    const orderIdx = Number(match[2]) - 1
    if (orderIdx >= 0 && orderIdx < nodes.length) return orderIdx
  }
  return 0
}
const dayAvailableWindow = computed(() => {
  const from = activeDay.value?.availableFrom
  const until = activeDay.value?.availableUntil
  if (from && until) return `可用时段 ${from}~${until}`
  if (from) return `${from} 后开始`
  if (until) return `${until} 前结束`
  return ''
})

const dayIssues = computed(() => activeDay.value.scheduleSummary?.issues || (activeDay.value.nodes || [])
  .filter((node) => !node.startTime || (node.requestedStartTime && node.startTime > node.requestedStartTime))
  .map((node) => ({ node: node.name, requestedStartTime: node.requestedStartTime,
    scheduledStartTime: node.startTime, reason: node.startTime ? '晚于原定时间' : '时间待调整' })))
const dayTime = computed(() => {
  const nodes = activeDay.value.nodes || []
  const isDay1 = activeDay.value.dayIndex === 1
  const originDur = isDay1 && nodes.length ? (Number(activeDay.value.originRoute?.durationMin) || 0) : 0
  const missingOrigin = isDay1 && Boolean(tripOrigin.value) && nodes.length > 0 && activeDay.value.originRoute?.durationMin == null
  return {
    visit: nodes.reduce((sum, n) => sum + (Number(n.visitDurationMin) || 0), 0),
    travel: nodes.slice(0, -1).reduce((sum, n) => sum + (hasTravelTime(n.nextRoute) ? Number(n.nextRoute.durationMin) : 0), 0) + originDur,
    meals: (activeDay.value.mealBreaks || []).reduce((sum, m) => sum + (Number(m.durationMin) || 0), 0),
    missing: missingOrigin || nodes.slice(0, -1).some((n) => !hasTravelTime(n.nextRoute)),
  }
})

function animateTitleSwap(forward) {
  const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches
  if (reduced || !eyebrowRef.value || !titleRef.value) return
  clearTimeout(titleTimer)
  const outY = forward ? -12 : 12
  const inY = forward ? 12 : -12
  const els = [eyebrowRef.value, titleRef.value]
  const anims = els.map((el) =>
    el.animate(
      [{ opacity: 1, transform: 'translateY(0)' }, { opacity: 0, transform: `translateY(${outY}px)` }],
      { duration: 150, easing: 'ease-out', fill: 'forwards' }
    )
  )
  titleTimer = setTimeout(() => {
    anims.forEach((a) => a.cancel())
    els.forEach((el) => {
      el.animate(
        [{ opacity: 0, transform: `translateY(${inY}px)` }, { opacity: 1, transform: 'translateY(0)' }],
        { duration: 220, easing: 'ease-out', fill: 'backwards' }
      )
    })
  }, 140)
}

function switchToSlot(nextSlot, forward) {
  const n = daysList.value.length
  if (n <= 1 || nextSlot === currentSlot.value) return
  currentSlot.value = nextSlot
  editingIdx.value = null
  draggingIdx.value = null
  dropTargetIdx.value = null
  dayAnimKey.value++

  const nextDay = daysList.value[nextSlot]
  if (nextDay) {
    expandedIdx.value = defaultExpandedIndex(nextDay.dayIndex)
    tripStore.setActiveDay(nextDay.dayIndex)
  } else {
    expandedIdx.value = null
  }
  animateTitleSwap(forward)
}

function stepDay(delta) {
  const n = daysList.value.length
  if (n <= 1 || delta === 0) return
  const nextSlot = ((currentSlot.value + delta) % n + n) % n
  switchToSlot(nextSlot, delta > 0)
}

function jumpToSlot(targetIdx) {
  if (targetIdx === currentSlot.value) return
  switchToSlot(targetIdx, targetIdx > currentSlot.value)
}

function isExpanded(idx) {
  return editingIdx.value === idx || expandedIdx.value === idx
}

function toggleEditNode(idx, node) {
  if (editingIdx.value === idx) {
    editingIdx.value = null
    expandedIdx.value = idx
    return
  }
  const existingOfficial = node.officialUrl || (node.bookingLinks || []).find((l) => l?.platform === '官网')?.url || ''
  const rawCost = isNonTicketNode(node)
    ? (node.estimatedCost ?? node.ticketPrice)
    : (node.ticketPrice ?? node.estimatedCost)
  const isUnverified = node.ticketCostStatus === 'unknown' || rawCost == null
  editForm.name = node.name || ''
  editForm.startTime = /^\d{2}:\d{2}$/.test(node.startTime || '') ? node.startTime : '09:00'
  editForm.visitDurationMin = Number(node.visitDurationMin ?? 90)
  editForm.costInput = isUnverified ? '' : String(rawCost)
  editForm.specialtyDishes = node.specialtyDishes || ''
  editForm.officialUrl = existingOfficial
  editForm.miniProgramName = node.miniProgramName || ''
  editForm.guideText = node.guideText || ''
  expandedIdx.value = idx
  editingIdx.value = idx
}

function cancelEditNode() {
  editingIdx.value = null
}

function saveNodeEdit(idx, node) {
  const cleanName = editForm.name.trim()
  if (!cleanName) {
    ElMessage.warning('地点名称不能为空')
    return
  }
  const rawUrl = editForm.officialUrl.trim()
  if (rawUrl && !sanitizeHttpUrl(rawUrl)) {
    ElMessage.warning('官网链接格式需以 http:// 或 https:// 开头')
    return
  }
  const rawCostStr = String(editForm.costInput ?? '').trim()
  const patch = {
    name: cleanName,
    startTime: editForm.startTime,
    visitDurationMin: node.nodeType === 'DESTINATION' ? 0 : Number(editForm.visitDurationMin) || 90,
    specialtyDishes: editForm.specialtyDishes,
    officialUrl: rawUrl,
    miniProgramName: editForm.miniProgramName,
    guideText: editForm.guideText,
  }
  if (isNonTicketNode(node)) {
    patch.estimatedCost = rawCostStr === '' ? null : Number(rawCostStr)
  } else {
    patch.ticketPrice = rawCostStr === '' ? null : Number(rawCostStr)
  }
  tripStore.updateNode(activeDay.value.dayIndex, idx, patch)
  editingIdx.value = null
  expandedIdx.value = idx
  ElMessage.success('已更新站点内容与预算时间轴')
}

function toggleDetails(idx) {
  if (expandedIdx.value === idx) {
    expandedIdx.value = null
    if (editingIdx.value === idx) editingIdx.value = null
  } else {
    editingIdx.value = null
    expandedIdx.value = idx
  }
}

function openNodeDetails(idx, node) {
  focusNode(activeDay.value.dayIndex, idx + 1, node)
}

function removeNodeAt(index) {
  const prevLen = (activeDay.value.nodes || []).length
  const prevExpanded = expandedIdx.value
  editingIdx.value = null
  tripStore.removeNode(activeDay.value.dayIndex, index)
  const nextLen = Math.max(0, prevLen - 1)
  if (!nextLen) {
    expandedIdx.value = null
  } else if (prevExpanded === index || (prevExpanded != null && prevExpanded >= nextLen)) {
    expandedIdx.value = Math.min(index, nextLen - 1)
  } else if (prevExpanded != null && prevExpanded > index) {
    expandedIdx.value = prevExpanded - 1
  }
}

onBeforeUnmount(() => {
  clearTimeout(titleTimer)
})
watch(() => tripStore.currentTrip.id, () => {
  editingIdx.value = null
  expandedIdx.value = defaultExpandedIndex(activeDay.value.dayIndex)
})
watch(
  () => [tripStore.selectedKey, activeDay.value.nodes?.[0]?.name || ''],
  ([key]) => {
    const match = String(key || '').match(/^(\d+)-(\d+)$/)
    if (!match) return
    const dayIdx = Number(match[1])
    const orderIdx = Number(match[2]) - 1
    if (dayIdx !== activeDay.value.dayIndex) return
    const len = (activeDay.value.nodes || []).length
    if (orderIdx >= 0 && orderIdx < len) {
      if (editingIdx.value !== null && editingIdx.value !== orderIdx) editingIdx.value = null
      expandedIdx.value = orderIdx
      nextTick(() => {
        const list = deckScrollRef.value
        const card = cardRefs.get(orderIdx)
        if (!list || !card) return
        const bounds = list.getBoundingClientRect()
        const position = card.getBoundingClientRect()
        if (orderIdx === 0) list.scrollTo({ top: 0 })
        else if (position.top < bounds.top || position.bottom > bounds.bottom) {
          list.scrollBy({ top: position.top - bounds.top - 10 })
        }
      })
    }
  }
)

function onDragStart(e, idx) {
  if (editingIdx.value === idx) {
    e.preventDefault()
    return
  }
  draggingIdx.value = idx
  dropTargetIdx.value = idx
  if (e.dataTransfer) {
    e.dataTransfer.effectAllowed = 'move'
    e.dataTransfer.setData('text/plain', String(idx))
  }
}

function onDragEnter(idx) {
  if (draggingIdx.value === null) return
  dropTargetIdx.value = idx
}

function onDragOver(idx) {
  if (draggingIdx.value === null) return
  dropTargetIdx.value = idx
}

function onDragLeave(e, idx) {
  if (dropTargetIdx.value !== idx) return
  const rel = e.relatedTarget
  if (rel && e.currentTarget.contains(rel)) return
  dropTargetIdx.value = null
}

function onDrop(targetIdx) {
  const fromIdx = draggingIdx.value
  if (fromIdx === null || fromIdx === targetIdx) {
    onDragEnd()
    return
  }
  const nodes = activeDay.value.nodes || []
  const nameA = nodes[fromIdx]?.name?.split('（')[0] || `第${fromIdx + 1}站`
  const nameB = nodes[targetIdx]?.name?.split('（')[0] || `第${targetIdx + 1}站`
  editingIdx.value = null
  expandedIdx.value = targetIdx
  tripStore.swapNodes(activeDay.value.dayIndex, fromIdx, targetIdx)
  ElMessage.success(`已交换「${nameA}」与「${nameB}」的游览顺序`)
  onDragEnd()
}

function onDragEnd() {
  draggingIdx.value = null
  dropTargetIdx.value = null
}

function focusNode(dayIndex, order, node) {
  const idx = order - 1
  if (editingIdx.value !== null && editingIdx.value !== idx) editingIdx.value = null
  expandedIdx.value = idx
  tripStore.selectNode(dayIndex, order)
  if (nodePosition(node)) {
    mapStore.focusNode(node)
  }
}

async function onRecalcDay(dayIndex) {
  try {
    const people = budget.value.legacyBudgetOrigin?.peopleUnknown ? legacyRoutePeople.value : undefined
    const res = await tripStore.recalcDayByAmap(dayIndex, recalcMode.value, people)
    if (res?.noRoute) return ElMessage.info('至少需要两个节点才能重算路线')
    const source = res?.routeSummary?.dataSource
    const causes = {
      AMAP_RATE_LIMIT: '高德请求限流或额度不足',
      AMAP_NETWORK: '后端无法连接高德',
      AMAP_TIMEOUT: '高德路线请求超时',
      AMAP_KEY_NOT_CONFIGURED: '未配置高德 Web 服务密钥',
      AMAP_AUTH: '高德 Web 服务鉴权失败',
      AMAP_SERVICE_UNAVAILABLE: '高德服务暂不可用',
      AMAP_INVALID_RESPONSE: '高德返回了无法读取的数据',
      AMAP_NO_ROUTE: '高德未返回可用路线',
    }
    const reason = (res?.routeSummary?.fallbackReasons || []).map((code) => causes[code]).filter(Boolean).join('、')
    if (res?.offlineDemo || source === 'fallback') ElMessage.warning(`${reason || '高德路线不可用'}，当前显示估算路段`)
    else if (source === 'mixed') ElMessage.warning(`${reason || '部分路段未取得高德路线'}，已用估算代替`)
    else ElMessage.success(`第 ${dayIndex} 天的路线已更新`)
  } catch (error) {
    ElMessage.error(formatApiError(error, '路线重算失败'))
  }
}

watch(
  () => tripStore.activeDayIndex,
  (newDayIdx) => {
    const slot = daysList.value.findIndex((d) => d.dayIndex === newDayIdx)
    if (slot >= 0 && slot !== currentSlot.value) {
      editingIdx.value = null
      currentSlot.value = slot
      dayAnimKey.value++
      expandedIdx.value = defaultExpandedIndex(newDayIdx)
    }
  }
)

watch(
  () => daysList.value.length,
  (len) => {
    if (currentSlot.value >= len) {
      currentSlot.value = 0
      expandedIdx.value = defaultExpandedIndex(activeDay.value.dayIndex)
    }
  }
)
</script>

<style scoped src="./TripSchedulePanel.css"></style>
