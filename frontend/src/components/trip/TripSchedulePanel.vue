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
import http, { formatApiError } from '../../api/http'
import { fetchDayWeather, formatWeekLabel, isRainyCast, resolveDayIso, weatherIcon } from '../../data/weather'
import {
  formatDayDate,
  formatTransitRoute,
  getTripOrigin,
  sanitizeHttpUrl,
} from '../../data/tripEdits'
import { ticketLabel } from '../../data/poiFacts'
import { DAY_PALETTE, nodePosition } from '../../data/wuhanScenicCards'
import { NON_TICKET_NODE_TYPES, buildAmapMarkerUri } from '../../data/wuhanPlaces'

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

const weatherState = ref(null)
const weatherLoading = ref(false)
const weatherError = ref('')
const rainPanelOpen = ref(false)
const indoorItems = ref([])
const indoorLoading = ref(false)
let weatherSeq = 0

const activeDayIso = computed(() =>
  activeDayDate.value?.iso || resolveDayIso(tripStore.currentTrip.startDate, activeDay.value?.dayIndex || 1)
)

const forecastCasts = computed(() =>
  (weatherState.value?.casts || []).map((cast) => {
    const shortDate = String(cast.date || '').length >= 10 ? String(cast.date).slice(5).replace('-', '/') : (cast.date || '')
    const weekLabel = formatWeekLabel(cast.week)
    const tempText = cast.dayTemp && cast.nightTemp ? `${cast.nightTemp}~${cast.dayTemp}℃` : ''
    const windText = cast.dayWind ? `${cast.dayWind}风${cast.dayPower ? ` ${cast.dayPower}级` : ''}` : ''
    return {
      ...cast,
      shortDate,
      weekLabel,
      icon: weatherIcon(cast),
      tempText,
      windText,
    }
  })
)

const dayWeatherChip = computed(() => {
  const data = weatherState.value
  if (weatherLoading.value && !data?.today) {
    return {
      icon: '⏳',
      text: '查天气…',
      temp: '',
      rainy: false,
      stale: true,
      unavailable: true,
      tip: '正在通过后端 /api/spatial/weather 查询武汉天气预报',
    }
  }
  if (!data || !data.today) {
    return {
      icon: '☁',
      text: '天气暂不可用',
      temp: '',
      rainy: false,
      stale: true,
      unavailable: true,
      tip: weatherError.value || '暂未获取到武汉实时天气，点击展开可重试或查看同片区室内替补',
    }
  }
  const requested = data.requestedDate || ''
  const matched = !requested || data.dateMatched !== false
  if (!matched) {

    const casts = data.casts || []
    const first = casts[0]
    return {
      icon: '☁',
      text: '暂无预报',
      temp: '',
      rainy: false,
      stale: true,
      unavailable: false,
      tip: first
        ? `高德预报只覆盖 ${first.date} 起 ${casts.length} 天，${requested} 超出范围 · 点击查看近几日趋势与室内替补`
        : '当前无法获取该日天气',
    }
  }
  const cast = data.today
  const temp =
    cast.dayTemp && cast.nightTemp ? `${cast.nightTemp}~${cast.dayTemp}℃` : ''
  const weekText = formatWeekLabel(cast.week)
  const windText = cast.dayWind ? ` · ${cast.dayWind}风${cast.dayPower ? `${cast.dayPower}级` : ''}` : ''
  return {
    icon: weatherIcon(cast),
    text: cast.dayWeather || '—',
    temp,
    rainy: Boolean(data.isRainy ?? isRainyCast(cast)),
    stale: false,
    unavailable: false,
    tip: `${cast.date}${weekText ? ` ${weekText}` : ''} ${cast.dayWeather}/${cast.nightWeather} ${temp}${windText} · 点击查看多日预报与室内替补`,
  }
})

function pickAnchorNode(day) {
  for (const node of day?.nodes || []) {
    const lng = Number(node?.location?.lng ?? node?.lng)
    const lat = Number(node?.location?.lat ?? node?.lat)
    if (!Number.isFinite(lng) || !Number.isFinite(lat)) continue
    const nodeType = String(node.nodeType || 'SCENIC').toUpperCase()
    if (!['SCENIC', 'CUSTOM'].includes(nodeType)) continue
    return { lng, lat, name: node.name, dayIndex: day.dayIndex }
  }
  return null
}

const activeRainAnchor = computed(() => {
  const current = pickAnchorNode(activeDay.value)
  if (current) return current
  for (const day of daysList.value) {
    const anchor = pickAnchorNode(day)
    if (anchor) return anchor
  }
  return null
})

const rainHint = computed(() => {
  const chip = dayWeatherChip.value
  if (!chip) return ''
  const anchor = activeRainAnchor.value
  const where = anchor ? `以「${anchor.name}」为锚点、同片区` : '同片区'
  const dateText = activeDayDate.value ? activeDayDate.value.short : '当日'
  if (chip.unavailable) {
    return `${dateText} 实时天气暂不可用，可点击「刷新天气」重试，或直接参考${where}室内景点：`
  }
  if (chip.stale) {
    return `${chip.tip.split(' · ')[0]}；下方保留近几日武汉趋势及${where}室内备选：`
  }
  if (chip.rainy) {
    return `${dateText} ${chip.text}，建议把户外行程换成室内。以下为${where}最近的室内景点：`
  }
  return `${dateText} ${chip.text} ${chip.temp}，若天气转雨可一键替换为${where}室内景点：`
})

async function loadDayWeather({ force = false } = {}) {
  const iso = activeDayIso.value
  const seq = ++weatherSeq
  weatherLoading.value = true
  weatherError.value = ''
  try {
    const data = await fetchDayWeather(iso, { force })
    if (seq !== weatherSeq) return
    weatherState.value = data || null
    if (!data?.today) {
      weatherError.value = data?.message === 'AMAP_WEATHER_UNAVAILABLE'
        ? '后端未配置高德 Web 服务 Key（AMAP_WEB_KEY）或高德天气暂不可用。'
        : '天气服务暂未返回预报数据，请稍后重试。'
    }
  } catch (err) {
    if (seq !== weatherSeq) return
    weatherState.value = null
    weatherError.value = formatApiError(err, '未能连接后端天气接口（/api/spatial/weather），请确认后端服务已启动')
  } finally {
    if (seq === weatherSeq) weatherLoading.value = false
  }
}

function refreshDayWeather() {
  void loadDayWeather({ force: true })
}

function toggleRainPanel() {
  rainPanelOpen.value = !rainPanelOpen.value
  if (rainPanelOpen.value) {
    if (!weatherState.value?.today && !weatherLoading.value) void loadDayWeather({ force: true })
    void loadIndoorAlternatives()
  }
}

async function loadIndoorAlternatives() {
  const anchor = activeRainAnchor.value
  indoorItems.value = []
  if (!anchor) return
  indoorLoading.value = true
  try {
    const exclude = daysList.value
      .flatMap((day) => (day.nodes || []).map((node) => node.poiId))
      .filter(Boolean)
      .join(',')
    const data = await http.get('/spatial/indoor-alternatives', {
      params: { lng: anchor.lng, lat: anchor.lat, exclude, limit: 4 },
      silentError: true,
      timeout: 15000,
    })
    indoorItems.value = data?.items || []
  } catch {
    indoorItems.value = []
  } finally {
    indoorLoading.value = false
  }
}

function addIndoorItem(item) {
  const dayIndex = activeDay.value?.dayIndex || activeRainAnchor.value?.dayIndex || 1
  const rawCost = item.cost != null && Number.isFinite(Number(item.cost)) && Number(item.cost) >= 0
    ? Number(item.cost)
    : null
  const indoorFacts = rawCost === 0
    ? { ticket: { status: 'free', amount: 0 } }
    : rawCost != null
      ? { ticket: { status: 'reference', amount: rawCost } }
      : { ticket: { status: 'unknown' } }
  const res = tripStore.addPlaceToDay(dayIndex, {
    name: item.name,
    poiId: item.poiId,
    nodeType: 'SCENIC',
    location: item.location,
    address: item.address,
    rating: item.rating,
    visitDurationMin: 120,
    ticketPrice: rawCost,
    estimatedCost: rawCost,
    poiFacts: indoorFacts,
  })
  if (res?.added) {
    ElMessage.success(`已把「${item.name}」加入 Day ${dayIndex}`)
    rainPanelOpen.value = false
  } else if (res?.duplicate) {
    ElMessage.info(`「${item.name}」已在 Day ${dayIndex} 行程中`)
  } else {
    ElMessage.warning('加入失败，请检查地点坐标是否在武汉范围内')
  }
}

const transitBadge = (nextRoute) => formatTransitRoute(nextRoute)
const tripOrigin = computed(() => getTripOrigin(tripStore.currentTrip))
const originNavUri = computed(() =>
  tripOrigin.value ? buildAmapMarkerUri(tripOrigin.value.lng, tripOrigin.value.lat, tripOrigin.value.name) : ''
)
const originDistanceText = computed(() => {
  const m = Number(activeDay.value?.originRoute?.distanceMeters)
  if (!Number.isFinite(m) || m <= 0) return ''
  return m < 1000 ? `${Math.round(m)}m` : `${(m / 1000).toFixed(1)}km`
})
function originSourceLabel(route) {
  if (!route) return ''
  if (route.source === 'amap') return '高德算路'
  if (route.source === 'same_location') return '同地点'
  return '估算'
}
function onClearOrigin() {
  tripStore.clearTripOrigin()
  ElMessage.info('已移除首日出发起点')
}
const isNonTicketNode = (node) => NON_TICKET_NODE_TYPES.includes(node?.nodeType)
const ridesFor = (route) => (route?.transit?.rides || []).filter(ride => ride.board && ride.alight)
const hasTravelTime = (route) => Boolean(route?.source && route.durationMin != null && Number.isFinite(Number(route.durationMin)))
const routeModeLabel = (mode) => ({ transit: '公交／地铁', walking: '步行', driving: '驾车', bicycling: '骑行' })[mode] || '交通'
const legSearch = ref(null)
const viaQuery = ref(false)
function saveLegDetails(dayIndex, index, event) {
  const fields = new FormData(event.currentTarget)
  if (!tripStore.updateLegDetails(dayIndex, index, fields.get('line'), fields.get('fare'))) {
    ElMessage.warning('请填写非负费用，最多两位小数')
  } else {
    ElMessage.success('交通设置已更新')
  }
}
async function useViaStation(day, index, event) {
  const selection = new FormData(event.currentTarget).get('station')
  if (selection === '' || viaQuery.value) return
  const station = day.transitReferences?.[Number(selection)]
  if (!station) return
  viaQuery.value = true
  try {
    if (await tripStore.routeLegViaStation(day.dayIndex, index, station)) {
      ElMessage.success(`已按「${station.name}」重算这段交通`)
    } else {
      ElMessage.warning('未取得完整的经站路线，已保留原方案')
    }
  } catch (error) {
    ElMessage.warning(formatApiError(error, '指定站路线查询失败'))
  } finally {
    viaQuery.value = false
  }
}
async function openLegSearch(day, index) {
  if (legSearch.value?.dayIndex === day.dayIndex && legSearch.value?.index === index) {
    legSearch.value = null
    return
  }
  const request = { dayIndex: day.dayIndex, index, from: day.nodes[index], to: day.nodes[index + 1], loading: true, options: [] }
  legSearch.value = request
  const token = legSearch.value
  const options = await tripStore.findLegOptions(day.dayIndex, index)
  if (legSearch.value !== token) return
  token.options = options
  token.loading = false
}
function chooseLeg(route) {
  const search = legSearch.value
  if (!search) return
  if (!tripStore.applyLegOption(search.dayIndex, search.index, search.from, search.to, route)) {
    ElMessage.warning('站点已改变，请重新查询。')
  }
  legSearch.value = null
}

function stationPoint(name, location) {
  if (!location) return null
  const [lng, lat] = String(location).split(',').map(Number)
  const station = { name, location: { lng, lat } }
  return nodePosition(station) ? station : null
}
function stationNav(name, location) {
  const station = stationPoint(name, location)
  return station ? buildAmapMarkerUri(station.location.lng, station.location.lat, name) : ''
}
function showStation(name, location) {
  const station = stationPoint(name, location)
  if (station) mapStore.focusStation(station)
}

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

watch(
  () => [activeDayIso.value, tripStore.currentTrip.id],
  () => {
    rainPanelOpen.value = false
    void loadDayWeather()
  },
  { immediate: true }
)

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

<style scoped>
.schedule-shell {
  display: flex;
  flex-direction: column;
  height: 100%;
  min-height: 0;
  gap: 8px;
}

.summary-strip {
  padding: 0 14px;
  flex-shrink: 0;
}
.summary-strip[open] { padding-bottom: 12px; }
.summary-strip > :not(summary) { margin-top: 8px; }
.budget-overview {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 4px 8px;
  min-height: 46px;
  padding: 6px 0;
  list-style: none;
  cursor: pointer;
  font-size: var(--text-detail);
  color: var(--muted);
}
.budget-overview::-webkit-details-marker { display: none; }
.budget-overview strong {
  color: var(--ink);
  font-size: 20px;
  font-variant-numeric: tabular-nums;
}
.budget-warning { color: #a33420; font-weight: 700; }
.budget-toggle {
  margin-left: auto;
  display: inline-flex;
  gap: 9px;
  align-items: center;
  color: #235b86;
  font-weight: 700;
}
.budget-toggle::after {
  content: "";
  width: 7px;
  height: 7px;
  border: solid currentColor;
  border-width: 0 2px 2px 0;
  transform: translateY(-2px) rotate(45deg);
}
.summary-strip[open] .budget-toggle::after { transform: translateY(2px) rotate(225deg); }
.summary-strip[open] .show-budget,
.summary-strip:not([open]) .hide-budget,
.summary-strip[open] .budget-limit { display: none; }
@media (min-width: 961px) {
  .summary-strip[open] { max-height: 32vh; overflow-y: auto; }
}

.summary-line {
  margin: 0;
  font-size: var(--text-detail);
  line-height: 1.45;
  color: var(--ink);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.budget-top-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.budget-total-group {
  display: inline-flex;
  align-items: baseline;
  gap: 6px;
}

.budget-label {
  font-size: var(--text-detail);
  font-weight: 700;
  color: var(--ink);
}

.budget-total-num {
  font-size: 20px;
  font-weight: 800;
  color: var(--ink);
}

.budget-calc-controls {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
}

.calc-pill {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 3px 8px;
  border: 1.5px solid var(--ink);
  border-radius: 9999px;
  background: #F4F9FF;
  font-size: var(--text-detail);
  font-weight: 700;
  color: var(--ink);
}

.calc-pill input {
  width: 52px;
  border: 0;
  border-bottom: 1.5px solid var(--ink);
  background: transparent;
  color: var(--ink);
  font-size: var(--text-detail);
  font-weight: 800;
  text-align: center;
  padding: 0 2px;
}

.calc-pill:first-child input {
  width: 64px;
}

.budget-chips-row {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.cost-chip {
  font-size: var(--text-detail);
  font-weight: 700;
  padding: 3px 10px;
  border-radius: 9999px;
  border: 1.5px solid rgba(16, 34, 63, 0.25);
  background: #FFFFFF;
  color: var(--ink);
}

.budget-alerts {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.alert-badge {
  font-size: var(--text-detail);
  font-weight: 700;
  padding: 2px 8px;
  border-radius: 8px;
  background: #FFF6DB;
  border: 1px solid #D99B26;
  color: #7A4B00;
}

.alert-badge.warn {
  background: #FFF1EC;
  border-color: #D45B47;
  color: #B43222;
}

.over-text {
  color: #D45B47;
}

.budget-track {
  width: 100%;
  height: 8px;
  background: var(--bg);
  border: 1.5px solid var(--ink);
  border-radius: 9999px;
  overflow: hidden;
}

.budget-fill {
  height: 100%;
  transition: width 0.3s ease;
}

.day-nav-header {
  display: flex;
  flex-direction: column;
  gap: 8px;
  flex-shrink: 0;
}

.day-pills-row {
  display: flex;
  flex-wrap: nowrap;
  min-width: 0;
  overflow-x: auto;
  overscroll-behavior-inline: contain;
  scroll-snap-type: x proximity;
  scrollbar-width: thin;
  padding: 2px 2px 5px;
  gap: 5px;
}

@media (min-width: 961px) {
  .day-pills-row {
    flex-wrap: wrap;
    overflow-x: visible;
    padding-bottom: 2px;
  }
}

.day-tab-pill {
  display: inline-flex;
  flex: 0 0 auto;
  white-space: nowrap;
  scroll-snap-align: start;
  align-items: center;
  gap: 4px;
  padding: 4px 9px;
  background: #FFFFFF;
  color: var(--muted);
  border: 2px solid var(--ink);
  border-radius: 9999px;
  font-size: 13px;
  font-weight: 700;
  cursor: pointer;
  transition: transform 0.14s ease, box-shadow 0.14s ease, color 0.14s ease;
}

.day-tab-pill .day-number {
  font-size: 13px;
}

.tab-date {
  font-size: 12px;
  padding: 1px 5px;
  border-radius: 9999px;
  background: rgba(255, 255, 255, 0.72);
  border: 1px solid rgba(16, 34, 63, 0.2);
}

.day-tab-pill.active {
  box-shadow: inset 0 0 0 1px var(--ink);
}

.day-title-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.day-title-left {
  min-width: 0;
}

.day-eyebrow {
  font-size: var(--text-detail);
  color: var(--sky);
  margin-bottom: 3px;
}

.day-heading {
  margin: 0;
  font-size: 20px;
  font-weight: 800;
  color: var(--ink);
  line-height: 1.25;
}

.recalc-btn {
  padding: 6px 13px;
  font-size: var(--text-detail);
  border-width: 2px;
  flex-shrink: 0;
}

.deck-stage {
  flex: 1;
  min-height: 0;
  position: relative;
  display: flex;
  align-items: stretch;
  padding-right: 26px;
}

.deck-scroll-wrap {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  overflow-x: visible;
  padding: 12px 16px 16px 12px;
}

.deck-list {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.spot-card {
  position: relative;
  background: #FFFFFF;
  border: 1px solid #bccbd8;
  border-radius: 16px;
  box-shadow: 0 2px 8px #10223f0d;
  padding: 10px 14px;
  opacity: 1;
  cursor: pointer;
  user-select: none;
  transform-origin: center center;
  transition:
    transform 0.28s cubic-bezier(0.22, 1.25, 0.36, 1),
    box-shadow 0.25s ease,
    padding 0.22s ease,
    opacity 0.2s ease,
    background-color 0.2s ease,
    border-color 0.2s ease;
  animation: deckCardIn 0.36s cubic-bezier(0.22, 1.15, 0.36, 1) both;
}

.spot-card:hover:not(.is-expanded) {
  opacity: 1;
  transform: translateY(-1px);
  box-shadow: 0 4px 12px #10223f19;
}

@keyframes deckCardIn {
  from {
    opacity: 0;
    transform: translateY(22px) scale(0.96);
  }
  to {
    opacity: 1;
    transform: translateY(0) scale(1);
  }
}

.spot-card.type-origin:not(.is-expanded) {
  border-left: 5px solid #2EB886;
}

.spot-card.type-transit:not(.is-expanded) {
  border-left: 5px solid #0EA5E9;
}

.spot-card.type-custom:not(.is-expanded) {
  border-left: 5px solid #F59E0B;
}

.spot-card.type-hotel:not(.is-expanded) {
  border-left: 5px solid #7C5CFC;
}

.spot-card.is-selected {
  background: #F4F9FF;
}

.spot-card.is-expanded {
  background: #FFFFFF;
  opacity: 1;
  z-index: 5;
  padding: 12px 15px;
  border-color: #7092ad;
  box-shadow: 0 7px 18px #10223f16;
}

.spot-card.is-selected.is-expanded {
  background: #FFFFFF;
  box-shadow: 0 0 0 2px #5b9bea38, 0 7px 18px #10223f16;
}

.spot-card.is-expanded .spot-title {
  font-size: 17px;
}

.spot-card.is-dragging {
  opacity: 0.45;
  cursor: grabbing;
  transform: scale(0.98);
}

.spot-card.is-drop-target {
  background: #FFFBE6;
  border-color: #FF8A3D;
  box-shadow: 0 0 0 3px rgba(255, 138, 61, 0.35), 4px 4px 0 #10223F;
  transform: translateY(-4px);
}

.spot-head {
  display: grid;
  gap: 4px;
}

.spot-head-left {
  display: flex;
  align-items: center;
  gap: 9px;
  min-width: 0;
}

.spot-num {
  width: 28px;
  height: 28px;
  border-radius: 9999px;
  border: 2px solid var(--ink);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  font-size: var(--text-detail);
  color: var(--ink);
  flex-shrink: 0;
}

.spot-title {
  font-family: inherit;
  font-size: 16px;
  font-weight: 800;
  color: var(--ink);
  background: transparent;
  border: 0;
  text-align: left;
  padding: 0;
  cursor: pointer;
  white-space: normal;
  overflow-wrap: anywhere;
}

.spot-title:hover { text-decoration: underline; }
.spot-title:focus-visible { outline-offset: 3px; }

.spot-head-right {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
  padding-left: 37px;
}

.duration-chip { font-size: var(--text-detail); color: var(--muted); }

.card-controls-group {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  flex-shrink: 0;
  margin-left: auto;
}

.card-control {
  border: 1.5px solid var(--ink);
  border-radius: 10px;
  background: #FFF;
  color: var(--ink);
  padding: 3px 8px;
  font-size: var(--text-detail);
  font-weight: 700;
  cursor: pointer;
}

.edit-control { background: #EEF6FF; }
.remove-control { background: #FFF1ED; }

.route-controls {
  flex: 1 0 100%;
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}
.route-select { border: 2px solid var(--ink); border-radius: 10px; background: #fff; color: var(--ink); padding: 5px 8px; font-size: var(--text-detail); font-weight: 700; }
.date-inline-picker { display: inline-flex; align-items: center; gap: 4px; border: 2px solid var(--ink); border-radius: 10px; background: #FFFBE6; padding: 3px 7px; font-size: var(--text-detail); font-weight: 700; color: var(--ink); }
.date-input { border: 0; background: transparent; color: var(--ink); font-size: var(--text-detail); font-weight: 700; font-family: inherit; padding: 0; }

.day-weather-pill { display: inline-flex; align-items: center; gap: 5px; font-family: inherit; font-size: 12.5px; font-weight: 700; padding: 4px 10px; border-radius: 10px; border: 2px solid var(--ink); background: #FFF7E6; color: #92400E; cursor: pointer; transition: transform 0.12s ease, box-shadow 0.12s ease; }
.day-weather-pill:hover { transform: translate(-1px, -1px); box-shadow: 2px 2px 0 var(--ink); }
.day-weather-pill.is-rainy { background: #E0F2FE; color: #075985; }
.day-weather-pill.is-open { background: #FDE68A; color: #78350F; }
.day-weather-pill.is-stale { background: #F1F5F9; color: #64748B; border-style: dashed; }
.dw-icon { font-size: 13px; }
.dw-temp { font-style: normal; font-size: 12px; opacity: 0.72; }
.dw-badge { font-size: 10.5px; font-weight: 700; padding: 1px 6px; border-radius: 9999px; background: var(--ink); color: #fff; }

.day-rain-panel { margin: 6px 4px 8px; padding: 10px 12px; border: 2px solid var(--ink); border-radius: 12px; background: #F0F9FF; }
.drp-head { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; margin-bottom: 6px; }
.drp-head strong { font-size: 13px; }
.drp-hint { flex: 1; min-width: 0; font-size: 12px; color: var(--muted); line-height: 1.45; }
.drp-refresh { font-size: 11.5px; padding: 2px 9px; flex-shrink: 0; border-width: 1.5px; }
.drp-close { border: none; background: transparent; font-size: 18px; line-height: 1; cursor: pointer; color: var(--ink); }
.drp-forecast-strip { display: grid; grid-template-columns: repeat(auto-fit, minmax(112px, 1fr)); gap: 6px; margin-bottom: 8px; }
.drp-cast-card { display: flex; flex-direction: column; gap: 2px; padding: 6px 8px; border: 1.5px solid rgba(16, 34, 63, 0.28); border-radius: 10px; background: #fff; font-size: 11.5px; color: var(--ink); }
.drp-cast-card.is-rainy { background: #E0F2FE; border-color: #0284C7; }
.drp-cast-card.is-active { border: 2px solid var(--ink); box-shadow: 2px 2px 0 var(--ink); background: #FFFBE6; }
.drp-cast-card.is-active.is-rainy { background: #BAE6FD; }
.drp-cast-date { font-size: 11px; color: var(--muted); font-weight: 700; }
.drp-cast-main { font-size: 12.5px; font-weight: 800; }
.drp-cast-temp { font-size: 11.5px; font-weight: 700; color: #334155; }
.drp-cast-wind { font-size: 10.5px; color: var(--muted); }
.drp-weather-warn { color: #9A3412; margin-bottom: 6px; }
.drp-list { list-style: none; margin: 0; padding: 0; display: flex; flex-wrap: wrap; gap: 6px; }
.drp-list li { display: flex; align-items: center; gap: 8px; padding: 6px 9px; border: 2px solid var(--ink); border-radius: 10px; background: #fff; }
.drp-item-main { display: flex; flex-direction: column; gap: 1px; min-width: 0; }
.drp-item-main strong { font-size: 12.5px; }
.drp-meta { font-size: 11px; color: var(--muted); }
.drp-add { font-size: 11.5px; padding: 2px 8px; flex-shrink: 0; }
.drp-empty { margin: 2px 0; font-size: 12px; color: var(--muted); }

.meal-breaks { display: flex; flex-wrap: wrap; gap: 6px; padding: 0 4px 4px; }
.day-time-summary { display: flex; flex-wrap: wrap; align-items: center; gap: 4px 12px; padding: 0 6px 3px; font-size: var(--text-detail); color: var(--muted); }
.day-window-chip {
  padding: 1px 8px;
  border-radius: 9999px;
  border: 1.5px solid #0284C7;
  background: #E0F2FE;
  color: #075985;
  font-weight: 700;
}
.planning-notes { font-size: var(--text-detail); margin: 2px 0; }
.planning-notes summary { cursor: pointer; font-weight: 700; }
.planning-notes ul { margin: 4px 0; padding-left: 17px; max-height: 8em; overflow: auto; }
.legacy-budget-note input { width: 4.5em; padding: 1px 3px; margin: 2px; }
.day-time-summary summary { cursor: pointer; color: var(--ink); }
.day-time-summary ul { margin: 4px 0 0; padding-left: 15px; }
.meal-chip { border: 1.5px solid var(--ink); border-radius: 10px; background: #FFF6DB; padding: 4px 10px; font-size: var(--text-detail); font-weight: 700; }

.mini-chip {
  font-size: var(--text-detail);
  padding: 2px 8px;
  border: 1.5px solid var(--ink);
  border-radius: 9999px;
  background: var(--bg);
  color: var(--ink);
  font-weight: 700;
}

.mini-chip.px-mono {
  font-size: var(--text-detail);
  padding: 3px 8px;
  letter-spacing: 0.02em;
}

.mini-chip.fee {
  background: #FFF5EB;
}

.mini-chip.hotel-chip {
  background: #EFE9FF;
}

.mini-chip.origin-chip {
  background: #E6F9F1;
  border-color: #1B8A61;
  color: #0F5132;
}

.mini-chip.transit-chip-tag {
  background: #E6F6FE;
  border-color: #0284C7;
  color: #0C4A6E;
}

.mini-chip.custom-chip {
  background: #FFF7E0;
  border-color: #D97706;
  color: #78350F;
}

.inline-add-point-btn {
  margin-left: auto;
  border: 1.5px solid var(--ink);
  border-radius: 9999px;
  background: #E6F6FE;
  color: #0C4A6E;
  font-size: var(--text-detail);
  font-weight: 800;
  padding: 2px 10px;
  cursor: pointer;
}

.inline-add-point-btn:hover {
  background: #CBEBFF;
}

.nearby-card-triggers {
  display: inline-flex;
  flex-wrap: wrap;
  gap: 5px;
}

.nearby-transit-trigger {
  border: 1.5px solid #0284C7;
  border-radius: 9999px;
  background: #E6F6FE;
  color: #0C4A6E;
  padding: 3px 10px;
  font-size: var(--text-detail);
  font-weight: 700;
  cursor: pointer;
}

.nearby-transit-trigger:hover {
  background: #CFEFFE;
}

.empty-add-btn {
  margin-top: 10px;
  padding: 6px 14px;
  font-size: var(--text-detail);
  border-width: 2px;
}

.per-person-chip {
  background: #EEF6FF;
  border-color: #2E7EE6;
  color: #10223F;
}

.origin-route-card {
  border: 2.5px solid #1B8A61;
  border-left: 6px solid #2EB886;
  border-radius: 14px;
  background: #E6F9F1;
  padding: 9px 12px;
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.origin-card-top {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 6px;
}

.origin-title-wrap {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
  min-width: 0;
}

.origin-pill {
  font-size: var(--text-detail);
  font-weight: 800;
  padding: 2px 8px;
  border-radius: 9999px;
  background: #2EB886;
  border: 1.5px solid var(--ink);
  color: #FFFFFF;
}

.origin-card-name {
  font-size: 14.5px;
  color: #0F5132;
}

.origin-top-actions {
  display: flex;
  align-items: center;
  gap: 6px;
}

.origin-nav-link {
  font-size: var(--text-detail);
  font-weight: 700;
  color: #2E7EE6;
  text-decoration: none;
}

.origin-nav-link:hover {
  text-decoration: underline;
}

.origin-leg-body {
  display: flex;
  flex-direction: column;
  gap: 5px;
  padding-top: 6px;
  border-top: 1.5px dashed rgba(27, 138, 97, 0.35);
}

.origin-leg-line {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 6px;
  font-size: var(--text-detail);
}

.origin-leg-summary {
  color: #0F5132;
  font-weight: 700;
}

.origin-source-tag {
  font-size: var(--text-detail);
  font-weight: 800;
  padding: 1px 7px;
  border-radius: 9999px;
  background: #FFFFFF;
  border: 1px solid #1B8A61;
  color: #0F5132;
}

.origin-recalc-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.origin-stale-warn {
  font-size: var(--text-detail);
  font-weight: 700;
  color: #8F3300;
}

.origin-recalc-btn {
  padding: 3px 11px;
  font-size: var(--text-detail);
  border-width: 1.5px;
}

.origin-leg-empty {
  font-size: var(--text-detail);
  color: #0F5132;
}

.swap-hint-pill {
  font-size: var(--text-detail);
  font-weight: 800;
  padding: 2px 9px;
  border-radius: 9999px;
  border: 1.5px solid var(--ink);
  background: var(--sun);
  color: var(--ink);
}

.drag-grip {
  font-size: 14px;
  font-weight: 900;
  letter-spacing: -1px;
  color: var(--muted);
  padding-left: 2px;
}

.spot-details-grid {
  display: grid;
  grid-template-rows: 0fr;
  opacity: 0;
  transition:
    grid-template-rows 0.26s cubic-bezier(0.22, 1.15, 0.36, 1),
    opacity 0.2s ease,
    margin-top 0.22s ease;
  margin-top: 0;
}

.spot-card.is-expanded .spot-details-grid {
  grid-template-rows: 1fr;
  opacity: 1;
  margin-top: 8px;
}

.spot-details-inner {
  min-height: 0;
  overflow: hidden;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.detail-meta-row {
  display: flex;
  flex-direction: column;
  gap: 5px;
  font-size: var(--text-detail);
  color: var(--muted);
  padding-top: 8px;
  border-top: 2px dashed rgba(16, 34, 63, 0.16);
}

.detail-meta-row strong {
  color: var(--ink);
}

.transit-chip {
  color: #2E7EE6;
  font-weight: 700;
}

.subway-chip {
  display: inline-flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 4px;
  width: fit-content;
  padding: 4px 10px;
  border-radius: 10px;
  background: #EEF6FF;
  border: 1.5px solid #5B9BEA;
  color: #10223F;
  font-size: var(--text-detail);
}

.specialty-tag {
  padding: 5px 10px;
  border-radius: 10px;
  background: #FFF2E8;
  border: 1.5px solid #FF8A3D;
  color: #8F3300;
  font-size: var(--text-detail);
  font-weight: 700;
}

.spot-guide {
  margin: 0;
  padding: 9px 11px;
  background: #F4F9FF;
  border: 1.5px solid var(--ink);
  border-radius: 10px;
  font-size: var(--text-detail);
  line-height: 1.55;
  color: var(--ink);
}

.spot-actions-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.spot-links {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
  font-size: var(--text-detail);
}

.spot-links a {
  color: #2E7EE6;
  font-weight: 700;
  text-decoration: none;
}

.spot-links a:hover {
  text-decoration: underline;
}

.mini-prog-btn {
  border: 1.5px solid var(--ink);
  border-radius: 9999px;
  background: #ECFAF3;
  color: #166534;
  padding: 3px 10px;
  font-size: var(--text-detail);
  font-weight: 700;
  cursor: pointer;
}

.nearby-hotel-trigger {
  border: 1.5px solid #7C5CFC;
  border-radius: 9999px;
  background: #F5F1FF;
  color: #4B2BB8;
  padding: 3px 10px;
  font-size: var(--text-detail);
  font-weight: 700;
  cursor: pointer;
}

.nearby-hotel-trigger:hover {
  background: #E9E0FF;
}

.spot-edit-form {
  padding: 10px;
  border-top: 2px dashed rgba(16, 34, 63, 0.2);
  background: #F8FBFF;
  border-radius: 12px;
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.edit-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 8px;
}

.edit-grid label {
  display: flex;
  flex-direction: column;
  gap: 4px;
  font-size: var(--text-detail);
  font-weight: 700;
  color: var(--ink);
}

.edit-grid label.span-2 {
  grid-column: 1 / -1;
}

.edit-grid input,
.edit-grid textarea {
  box-sizing: border-box;
  width: 100%;
  padding: 6px 8px;
  border: 1.5px solid var(--ink);
  border-radius: 8px;
  background: #FFFFFF;
  color: var(--ink);
  font-family: inherit;
  font-size: var(--text-detail);
}

.edit-grid input {
  height: 34px;
  line-height: 1.2;
}

.edit-form-actions {
  display: flex;
  gap: 8px;
  justify-content: flex-end;
}

.edit-save-btn,
.edit-cancel-btn {
  padding: 5px 14px;
  font-size: var(--text-detail);
  border-width: 2px;
}

.empty-day {
  padding: 28px 16px;
  text-align: center;
  font-size: 14px;
  color: var(--muted);
}

.day-pager {
  position: absolute;
  right: 0;
  top: 48%;
  transform: translateY(-50%);
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 10px;
  z-index: 45;
  user-select: none;
}

.pager-col {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 4px;
  font-family: var(--px-font);
  font-size: 8px;
  color: #7d93b8;
}

.arrow-btn {
  cursor: pointer;
  padding: 2px;
}
.arrow-btn:hover {
  color: var(--ink);
}

.pager-scroll-txt {
  font-size: 6px;
  writing-mode: vertical-rl;
  letter-spacing: 0.1em;
}

.pager-dots {
  display: flex;
  flex-direction: column;
  gap: 9px;
}

.pager-dot {
  width: 8px;
  height: 8px;
  padding: 0;
  border: 0;
  border-radius: 9999px;
  background: #b9cbe6;
  cursor: pointer;
  transition: transform 0.25s ease, background-color 0.25s ease;
}

.pager-dot.active {
  background: var(--ink);
  transform: scale(1.45);
}

.interaction-tip {
  flex-shrink: 0;
  text-align: center;
  font-size: var(--text-detail);
  font-weight: 600;
  color: var(--muted);
  padding: 5px 10px;
  background: rgba(255, 255, 255, 0.7);
  border: 1.5px solid rgba(16, 34, 63, 0.2);
  border-radius: 9999px;
}
.day-eyebrow { color: #365978; letter-spacing: 0.015em; }
.mini-chip { font-variant-numeric: tabular-nums; }
.cost-explanation { font-size: var(--text-detail); color: #34516b; min-width: 0; }
.cost-explanation summary { cursor: pointer; text-decoration: underline; text-underline-offset: 3px; }
.cost-explanation p, .cost-explanation ul { margin: 5px 0; }
.ride-plan, .day-stations { margin: 8px 0; padding: 10px 12px; border: 1px solid #bdd2e2; border-radius: 10px; background: #f1f8fc; font-size: var(--text-detail); color: #244969; }
.day-stations ul { margin: 4px 0; padding-left: 20px; }
.ride-step { display: flex; flex-wrap: wrap; align-items: center; gap: 6px 12px; margin-top: 5px; }
.ride-heading { display: flex; flex-wrap: wrap; justify-content: space-between; gap: 4px 10px; }
.ride-step a, .day-stations a { margin-inline: 6px; color: #245780; }
.ride-line { border-radius: 7px; background: #dceaf7; padding: 4px 8px; font-weight: 700; }
.ride-line small { display: block; font-size: .875rem; font-weight: 500; }
.station-link { border: 0; color: #174f7b; background: none; text-decoration: underline; font: inherit; cursor: pointer; padding: 4px 0; }
.leg-overview { display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 3px 10px; margin-top: 7px; color: #315577; font-size: var(--text-detail); }
.leg-options { font-size: var(--text-detail); }
.leg-edit { display: flex; align-items: end; flex-wrap: wrap; gap: 8px; margin: 8px 0; }
.leg-edit label { display: grid; gap: 4px; max-width: 100%; }
.leg-edit :is(input, select) { box-sizing: border-box; min-height: 30px; width: 10rem; max-width: 100%; }
.leg-option-list > div { display: flex; flex-wrap: wrap; gap: 4px 10px; align-items: center; border-top: 1px solid #d7e2eb; padding: 6px 0; }
.travel-connector { margin: 1px 8px; padding: 2px 0 2px 14px; border-left: 2px solid #b6cfe2; font-size: var(--text-detail); color: #315577; }
.travel-connector summary { cursor: pointer; padding: 6px 4px; }
.travel-connector summary span + span { margin-left: 10px; color: var(--muted); }
.summary-strip .budget-calc-controls { gap: 6px 10px; }
.summary-strip .calc-pill { border: 1px solid #bdd0de; border-radius: 8px; padding: 4px 8px; color: #37516a; background: #f6f9fc; }
.summary-strip .cost-chip { border-color: transparent; background: #edf3f7; color: #294761; }
.deck-stage { padding-right: 0; }

@media (max-width: 960px) {
  .day-pager { display: none; }
  .schedule-shell { height: auto; }
  .deck-stage { flex: none; padding-right: 0; }
  .deck-scroll-wrap { overflow: visible; padding: 8px 2px 12px; }
}
</style>
