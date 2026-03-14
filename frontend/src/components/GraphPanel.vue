<template>
  <div class="graph-panel">
    <div class="panel-header">
      <span class="panel-title">Graph Relationship Visualization</span>
      <!-- 顶部工具栏 (Internal Top Right) -->
      <div class="header-tools">
        <!-- View Mode Toggle (Pillar 10) -->
        <div class="view-mode-toggle">
          <button
            class="mode-btn"
            :class="{ active: viewMode === 'force' }"
            @click="viewMode = 'force'"
          >Force Layout</button>
          <button
            class="mode-btn"
            :class="{ active: viewMode === 'proposition' }"
            @click="viewMode = 'proposition'"
          >Proposition Mode</button>
        </div>
        <button class="tool-btn" @click="$emit('refresh')" :disabled="loading" title="刷新图谱">
          <span class="icon-refresh" :class="{ 'spinning': loading }">↻</span>
          <span class="btn-text">Refresh</span>
        </button>
        <button class="tool-btn" @click="$emit('toggle-maximize')" title="最大化/还原">
          <span class="icon-maximize">⛶</span>
        </button>
      </div>
    </div>

    <!-- Temporal Filter Controls (Pillar 4) -->
    <div class="temporal-controls" v-if="graphData && graphData.edges && graphData.edges.length > 0">
      <div class="temporal-slider-row">
        <span class="temporal-label">Snapshot:</span>
        <input
          type="range"
          class="temporal-slider"
          :min="temporalMin"
          :max="temporalMax"
          v-model="temporalCurrent"
          @input="onTemporalChange"
        />
        <span class="temporal-time">{{ temporalTimeLabel }}</span>
      </div>
      <div class="temporal-toggles">
        <button
          class="toggle-btn"
          :class="{ active: showActive }"
          @click="showActive = !showActive; onTemporalChange()"
        >Active</button>
        <button
          class="toggle-btn"
          :class="{ active: showInvalidated }"
          @click="showInvalidated = !showInvalidated; onTemporalChange()"
        >Invalidated</button>
        <button
          class="toggle-btn"
          :class="{ active: showExpired }"
          @click="showExpired = !showExpired; onTemporalChange()"
        >Expired</button>
        <button class="toggle-btn animate-btn" @click="animateTemporal">&#9654; Animate</button>
      </div>
    </div>

    <div class="graph-container" ref="graphContainer">
      <!-- 图谱可视化 -->
      <div v-if="graphData" class="graph-view">
        <svg ref="graphSvg" class="graph-svg"></svg>

        <!-- Node Inspector Sidebar (Pillar 5) -->
        <div v-if="selectedNode" class="node-inspector">
          <div class="inspector-header">
            <span class="inspector-title">{{ selectedNode.nodeName }}</span>
            <button class="close-btn" @click="selectedNode = null">&#x2715;</button>
          </div>
          <div class="inspector-body">
            <div class="inspector-row">
              <span class="label">Type</span>
              <span class="badge entity-badge">{{ selectedNode.entityType }}</span>
            </div>
            <div class="inspector-row">
              <span class="label">Influence</span>
              <span class="value">{{ selectedNode.influenceWeight != null ? selectedNode.influenceWeight.toFixed(1) : '—' }}</span>
            </div>
            <div class="inspector-row">
              <span class="label">Community</span>
              <span class="value">{{ selectedNode.community != null ? selectedNode.community : '—' }}</span>
            </div>
            <div class="inspector-row">
              <span class="label">In-degree</span>
              <span class="value">{{ selectedNode.inDegree }}</span>
            </div>
            <div class="inspector-row">
              <span class="label">Out-degree</span>
              <span class="value">{{ selectedNode.outDegree }}</span>
            </div>
          </div>
        </div>

        <!-- 构建中/模拟中提示 -->
        <div v-if="currentPhase === 1 || isSimulating" class="graph-building-hint">
          <div class="memory-icon-wrapper">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" class="memory-icon">
              <path d="M9.5 2A2.5 2.5 0 0 1 12 4.5v15a2.5 2.5 0 0 1-4.96.44 2.5 2.5 0 0 1-2.96-3.08 3 3 0 0 1-.34-5.58 2.5 2.5 0 0 1 1.32-4.24 2.5 2.5 0 0 1 4.44-4.04z" />
              <path d="M14.5 2A2.5 2.5 0 0 0 12 4.5v15a2.5 2.5 0 0 0 4.96.44 2.5 2.5 0 0 0 2.96-3.08 3 3 0 0 0 .34-5.58 2.5 2.5 0 0 0-1.32-4.24 2.5 2.5 0 0 0-4.44-4.04z" />
            </svg>
          </div>
          {{ isSimulating ? 'GraphRAG长短期记忆实时更新中' : '实时更新中...' }}
        </div>

        <!-- 模拟结束后的提示 -->
        <div v-if="showSimulationFinishedHint" class="graph-building-hint finished-hint">
          <div class="hint-icon-wrapper">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" class="hint-icon">
              <circle cx="12" cy="12" r="10"></circle>
              <line x1="12" y1="16" x2="12" y2="12"></line>
              <line x1="12" y1="8" x2="12.01" y2="8"></line>
            </svg>
          </div>
          <span class="hint-text">还有少量内容处理中，建议稍后手动刷新图谱</span>
          <button class="hint-close-btn" @click="dismissFinishedHint" title="关闭提示">
            <svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2">
              <line x1="18" y1="6" x2="6" y2="18"></line>
              <line x1="6" y1="6" x2="18" y2="18"></line>
            </svg>
          </button>
        </div>

        <!-- 节点/边详情面板 -->
        <div v-if="selectedItem" class="detail-panel">
          <div class="detail-panel-header">
            <span class="detail-title">{{ selectedItem.type === 'node' ? 'Node Details' : 'Relationship' }}</span>
            <span v-if="selectedItem.type === 'node'" class="detail-type-badge" :style="{ background: selectedItem.color, color: '#fff' }">
              {{ selectedItem.entityType }}
            </span>
            <button class="detail-close" @click="closeDetailPanel">×</button>
          </div>

          <!-- 节点详情 -->
          <div v-if="selectedItem.type === 'node'" class="detail-content">
            <div class="detail-row">
              <span class="detail-label">Name:</span>
              <span class="detail-value">{{ selectedItem.data.name }}</span>
            </div>
            <div class="detail-row">
              <span class="detail-label">UUID:</span>
              <span class="detail-value uuid-text">{{ selectedItem.data.uuid }}</span>
            </div>
            <div class="detail-row" v-if="selectedItem.data.created_at">
              <span class="detail-label">Created:</span>
              <span class="detail-value">{{ formatDateTime(selectedItem.data.created_at) }}</span>
            </div>

            <!-- Properties -->
            <div class="detail-section" v-if="selectedItem.data.attributes && Object.keys(selectedItem.data.attributes).length > 0">
              <div class="section-title">Properties:</div>
              <div class="properties-list">
                <div v-for="(value, key) in selectedItem.data.attributes" :key="key" class="property-item">
                  <span class="property-key">{{ key }}:</span>
                  <span class="property-value">{{ value || 'None' }}</span>
                </div>
              </div>
            </div>

            <!-- Summary -->
            <div class="detail-section" v-if="selectedItem.data.summary">
              <div class="section-title">Summary:</div>
              <div class="summary-text">{{ selectedItem.data.summary }}</div>
            </div>

            <!-- Labels -->
            <div class="detail-section" v-if="selectedItem.data.labels && selectedItem.data.labels.length > 0">
              <div class="section-title">Labels:</div>
              <div class="labels-list">
                <span v-for="label in selectedItem.data.labels" :key="label" class="label-tag">
                  {{ label }}
                </span>
              </div>
            </div>
          </div>

          <!-- 边详情 -->
          <div v-else class="detail-content">
            <!-- 自环组详情 -->
            <template v-if="selectedItem.data.isSelfLoopGroup">
              <div class="edge-relation-header self-loop-header">
                {{ selectedItem.data.source_name }} - Self Relations
                <span class="self-loop-count">{{ selectedItem.data.selfLoopCount }} items</span>
              </div>

              <div class="self-loop-list">
                <div
                  v-for="(loop, idx) in selectedItem.data.selfLoopEdges"
                  :key="loop.uuid || idx"
                  class="self-loop-item"
                  :class="{ expanded: expandedSelfLoops.has(loop.uuid || idx) }"
                >
                  <div
                    class="self-loop-item-header"
                    @click="toggleSelfLoop(loop.uuid || idx)"
                  >
                    <span class="self-loop-index">#{{ idx + 1 }}</span>
                    <span class="self-loop-name">{{ loop.name || loop.fact_type || 'RELATED' }}</span>
                    <span class="self-loop-toggle">{{ expandedSelfLoops.has(loop.uuid || idx) ? '−' : '+' }}</span>
                  </div>

                  <div class="self-loop-item-content" v-show="expandedSelfLoops.has(loop.uuid || idx)">
                    <div class="detail-row" v-if="loop.uuid">
                      <span class="detail-label">UUID:</span>
                      <span class="detail-value uuid-text">{{ loop.uuid }}</span>
                    </div>
                    <div class="detail-row" v-if="loop.fact">
                      <span class="detail-label">Fact:</span>
                      <span class="detail-value fact-text">{{ loop.fact }}</span>
                    </div>
                    <div class="detail-row" v-if="loop.fact_type">
                      <span class="detail-label">Type:</span>
                      <span class="detail-value">{{ loop.fact_type }}</span>
                    </div>
                    <div class="detail-row" v-if="loop.created_at">
                      <span class="detail-label">Created:</span>
                      <span class="detail-value">{{ formatDateTime(loop.created_at) }}</span>
                    </div>
                    <div v-if="loop.episodes && loop.episodes.length > 0" class="self-loop-episodes">
                      <span class="detail-label">Episodes:</span>
                      <div class="episodes-list compact">
                        <span v-for="ep in loop.episodes" :key="ep" class="episode-tag small">{{ ep }}</span>
                      </div>
                    </div>
                  </div>
                </div>
              </div>
            </template>

            <!-- 普通边详情 -->
            <template v-else>
              <div class="edge-relation-header">
                {{ selectedItem.data.source_name }} → {{ selectedItem.data.name || 'RELATED_TO' }} → {{ selectedItem.data.target_name }}
              </div>

              <div class="detail-row">
                <span class="detail-label">UUID:</span>
                <span class="detail-value uuid-text">{{ selectedItem.data.uuid }}</span>
              </div>
              <div class="detail-row">
                <span class="detail-label">Label:</span>
                <span class="detail-value">{{ selectedItem.data.name || 'RELATED_TO' }}</span>
              </div>
              <div class="detail-row">
                <span class="detail-label">Type:</span>
                <span class="detail-value">{{ selectedItem.data.fact_type || 'Unknown' }}</span>
              </div>
              <div class="detail-row" v-if="selectedItem.data.fact">
                <span class="detail-label">Fact:</span>
                <span class="detail-value fact-text">{{ selectedItem.data.fact }}</span>
              </div>

              <!-- Episodes -->
              <div class="detail-section" v-if="selectedItem.data.episodes && selectedItem.data.episodes.length > 0">
                <div class="section-title">Episodes:</div>
                <div class="episodes-list">
                  <span v-for="ep in selectedItem.data.episodes" :key="ep" class="episode-tag">
                    {{ ep }}
                  </span>
                </div>
              </div>

              <div class="detail-row" v-if="selectedItem.data.created_at">
                <span class="detail-label">Created:</span>
                <span class="detail-value">{{ formatDateTime(selectedItem.data.created_at) }}</span>
              </div>
              <div class="detail-row" v-if="selectedItem.data.valid_at">
                <span class="detail-label">Valid From:</span>
                <span class="detail-value">{{ formatDateTime(selectedItem.data.valid_at) }}</span>
              </div>
            </template>
          </div>
        </div>
      </div>

      <!-- 加载状态 -->
      <div v-else-if="loading" class="graph-state">
        <div class="loading-spinner"></div>
        <p>图谱数据加载中...</p>
      </div>

      <!-- 等待/空状态 -->
      <div v-else class="graph-state">
        <div class="empty-icon">❖</div>
        <p class="empty-text">等待本体生成...</p>
      </div>
    </div>

    <!-- GraphLegend component (Pillar 2) -->
    <GraphLegend v-if="graphData" />

    <!-- 显示边标签开关 -->
    <div v-if="graphData" class="edge-labels-toggle">
      <label class="toggle-switch">
        <input type="checkbox" v-model="showEdgeLabels" />
        <span class="slider"></span>
      </label>
      <span class="toggle-label">Show Edge Labels</span>
    </div>
  </div>
</template>

<script setup>
import { ref, onMounted, onUnmounted, watch, nextTick, computed } from 'vue'
import * as d3 from 'd3'
import GraphLegend from './GraphLegend.vue'

const props = defineProps({
  graphData: Object,
  loading: Boolean,
  currentPhase: Number,
  isSimulating: Boolean
})

const emit = defineEmits(['refresh', 'toggle-maximize', 'node-selected'])

const graphContainer = ref(null)
const graphSvg = ref(null)
const selectedItem = ref(null)
const showEdgeLabels = ref(true)
const expandedSelfLoops = ref(new Set())
const showSimulationFinishedHint = ref(false)
const wasSimulating = ref(false)

// Pillar 5: selected node for inspector sidebar
const selectedNode = ref(null)

// Pillar 10: view mode
const viewMode = ref('force')

// Pillar 4: temporal filter state
const temporalMin = ref(0)
const temporalMax = ref(100)
const temporalCurrent = ref(100)
const showActive = ref(true)
const showInvalidated = ref(false)
const showExpired = ref(false)
const temporalTimeLabel = ref('Now')
const filteredEdges = ref(null)

// ============== Visual Grammar (Pillar 2 / Doc 04) ==============

const COLOR_PALETTE = {
  // Warm = Individual
  'Person': '#E74C3C', 'Student': '#E67E22', 'Professor': '#F1C40F',
  'Journalist': '#FAD7A0', 'Official': '#F8C8C8', 'Lawyer': '#E59866',
  'Doctor': '#F0B27A', 'Celebrity': '#F9E79F', 'Executive': '#EDBB99',
  // Cool = Institutional
  'Organization': '#2980B9', 'GovernmentAgency': '#1A5276',
  'University': '#1ABC9C', 'MediaOutlet': '#5DADE2', 'NGO': '#8E44AD',
  'Company': '#2471A3', 'School': '#148F77', 'Hospital': '#117A65',
  'Ministry': '#154360', 'RegulatoryAgency': '#1B2631',
  // Special
  '_high_influence': '#D4AC0D', '_isolated': '#95A5A6', '_expired': '#BDC3C7',
  '_default': '#7F8C8D'
}

function getNodeColor(entityType, influenceWeight) {
  if (influenceWeight >= 9.0) return COLOR_PALETTE['_high_influence']
  return COLOR_PALETTE[entityType] || COLOR_PALETTE['_default']
}

function getNodeRadius(influenceWeight, baseRadius) {
  const base = baseRadius || 12
  const w = influenceWeight || 5
  if (w >= 9.0) return base * 1.8
  if (w >= 6.0) return base * 1.2
  if (w >= 3.0) return base * 0.8
  return base * 0.5
}

function getNodePath(entityType, influenceWeight) {
  const r = getNodeRadius(influenceWeight, 12)
  const et = (entityType || '').toLowerCase()

  if (influenceWeight >= 9.0) {
    return d3.symbol().type(d3.symbolStar).size(r * r * 3)()
  }
  if (['ministry', 'regulatoryagency', 'governmentagency', 'court', 'official'].some(t => et.includes(t))) {
    return d3.symbol().type(d3.symbolTriangle).size(r * r * 3)()
  }
  if (['mediaoutlet', 'newspaper', 'tvnetwork', 'socialplatform', 'journalist'].some(t => et.includes(t))) {
    return d3.symbol().type(d3.symbolWye).size(r * r * 3)()
  }
  if (['university', 'company', 'ngo', 'organization', 'school', 'hospital'].some(t => et.includes(t))) {
    return d3.symbol().type(d3.symbolSquare).size(r * r * 3)()
  }
  return d3.symbol().type(d3.symbolCircle).size(r * r * 3)()
}

function getEdgeStyle(edge) {
  if (edge.expired_at) return { dashArray: '2,2', opacity: 0.3, color: '#BDC3C7' }
  if (edge.invalid_at) return { dashArray: '6,3', opacity: 0.5, color: '#95A5A6' }
  return { dashArray: null, opacity: 0.8, color: null }
}

const EDGE_VERB_MAP = {
  'WORKS_FOR': 'works for', 'OPPOSES': 'opposes', 'SUPPORTS': 'supports',
  'AFFILIATED_WITH': 'affiliated with', 'REPORTS_ON': 'reports on',
  'STUDIES_AT': 'studies at', 'REPRESENTS': 'represents',
  'COMPETES_WITH': 'competes with', 'FUNDS': 'funds', 'CONTROLS': 'controls',
  'COLLABORATES_WITH': 'collaborates with', 'REGULATES': 'regulates',
  'COMMENTS_ON': 'comments on', 'RESPONDS_TO': 'responds to'
}

function getEdgeVerb(edgeType) {
  if (!edgeType) return ''
  return EDGE_VERB_MAP[edgeType] || edgeType.toLowerCase().replace(/_/g, ' ')
}

// ============== Temporal Filter Logic (Pillar 4) ==============

function filterEdgesAtTime(edges, t, showActiveFlag, showInvalidatedFlag, showExpiredFlag) {
  if (!edges) return []
  const cutoff = new Date(t)
  return edges.filter(e => {
    const validAt = e.valid_at ? new Date(e.valid_at) : null
    const invalidAt = e.invalid_at ? new Date(e.invalid_at) : null
    const expiredAt = e.expired_at ? new Date(e.expired_at) : null

    const isActive = validAt && validAt <= cutoff && !invalidAt && !expiredAt
    const isInvalidated = invalidAt && invalidAt <= cutoff && !expiredAt
    const isExpired = expiredAt && expiredAt <= cutoff

    return (showActiveFlag && isActive) ||
           (showInvalidatedFlag && isInvalidated) ||
           (showExpiredFlag && isExpired)
  })
}

function onTemporalChange() {
  if (!props.graphData?.edges) return
  const allEdges = props.graphData.edges

  const times = allEdges
    .map(e => e.valid_at ? new Date(e.valid_at).getTime() : null)
    .filter(Boolean)
  if (times.length === 0) return

  const minTime = Math.min(...times)
  const maxTime = Date.now()
  const t = new Date(minTime + (temporalCurrent.value / 100) * (maxTime - minTime))

  temporalTimeLabel.value = t.toLocaleDateString()
  filteredEdges.value = filterEdgesAtTime(
    allEdges, t, showActive.value, showInvalidated.value, showExpired.value
  )

  updateEdgeVisibility()
}

function updateEdgeVisibility() {
  if (!graphSvg.value) return
  const svg = d3.select(graphSvg.value)
  const filteredSet = filteredEdges.value
    ? new Set(filteredEdges.value.map(e => e.uuid))
    : null

  svg.selectAll('.edge-line, .link, path.link-path')
    .each(function(d) {
      if (!filteredSet) {
        d3.select(this).style('display', null)
        return
      }
      const edgeId = d?.rawData?.uuid || d?.uuid || d?.id
      d3.select(this).style('display', filteredSet.has(edgeId) ? null : 'none')
    })
}

function animateTemporal() {
  let pos = 0
  const step = () => {
    if (pos > 100) return
    temporalCurrent.value = pos++
    onTemporalChange()
    setTimeout(step, 100)
  }
  step()
}

// ============== End Temporal Logic ==============

const dismissFinishedHint = () => {
  showSimulationFinishedHint.value = false
}

watch(() => props.isSimulating, (newValue) => {
  if (wasSimulating.value && !newValue) {
    showSimulationFinishedHint.value = true
  }
  wasSimulating.value = newValue
}, { immediate: true })

const toggleSelfLoop = (id) => {
  const newSet = new Set(expandedSelfLoops.value)
  if (newSet.has(id)) {
    newSet.delete(id)
  } else {
    newSet.add(id)
  }
  expandedSelfLoops.value = newSet
}

// entityTypes computed — used for fallback color if Visual Grammar color not matched
const entityTypes = computed(() => {
  if (!props.graphData?.nodes) return []
  const typeMap = {}
  const colors = ['#FF6B35', '#004E89', '#7B2D8E', '#1A936F', '#C5283D', '#E9724C', '#3498db', '#9b59b6', '#27ae60', '#f39c12']

  props.graphData.nodes.forEach(node => {
    const type = node.labels?.find(l => l !== 'Entity') || 'Entity'
    if (!typeMap[type]) {
      typeMap[type] = { name: type, count: 0, color: colors[Object.keys(typeMap).length % colors.length] }
    }
    typeMap[type].count++
  })
  return Object.values(typeMap)
})

const formatDateTime = (dateStr) => {
  if (!dateStr) return ''
  try {
    const date = new Date(dateStr)
    return date.toLocaleString('en-US', {
      month: 'short',
      day: 'numeric',
      year: 'numeric',
      hour: 'numeric',
      minute: '2-digit',
      hour12: true
    })
  } catch {
    return dateStr
  }
}

const closeDetailPanel = () => {
  selectedItem.value = null
  expandedSelfLoops.value = new Set()
}

let currentSimulation = null
let linkLabelsRef = null
let linkLabelBgRef = null
let edgeLabelsRef = null  // Pillar 10: proposition mode edge labels
let edgeTooltip = null    // Pillar 5: edge hover tooltip

const renderGraph = () => {
  if (!graphSvg.value || !props.graphData) return

  if (currentSimulation) {
    currentSimulation.stop()
  }

  const container = graphContainer.value
  const width = container.clientWidth
  const height = container.clientHeight

  const svg = d3.select(graphSvg.value)
    .attr('width', width)
    .attr('height', height)
    .attr('viewBox', `0 0 ${width} ${height}`)

  svg.selectAll('*').remove()

  const nodesData = props.graphData.nodes || []
  const edgesData = props.graphData.edges || []

  if (nodesData.length === 0) return

  // Initialize temporal range when graph data loads (Pillar 4)
  const edgeTimes = edgesData
    .map(e => e.valid_at ? new Date(e.valid_at).getTime() : null)
    .filter(Boolean)
  if (edgeTimes.length > 0) {
    temporalMin.value = 0
    temporalMax.value = 100
    temporalCurrent.value = 100
    temporalTimeLabel.value = 'Now'
  }

  // Prep data
  const nodeMap = {}
  nodesData.forEach(n => { nodeMap[n.uuid] = n })

  const nodes = nodesData.map(n => ({
    id: n.uuid,
    name: n.name || 'Unnamed',
    type: n.labels?.find(l => l !== 'Entity') || 'Entity',
    labels: n.labels || [],
    rawData: n,
    // Analytics data — populated from analyticsData if available, else defaults
    _influenceWeight: 5.5,
    _community: null,
    _inDegree: 0,
    _outDegree: 0,
  }))

  const nodeIds = new Set(nodes.map(n => n.id))

  // Compute in/out degree from edges
  const inDegreeMap = {}
  const outDegreeMap = {}
  edgesData.forEach(e => {
    if (nodeIds.has(e.source_node_uuid) && nodeIds.has(e.target_node_uuid)) {
      outDegreeMap[e.source_node_uuid] = (outDegreeMap[e.source_node_uuid] || 0) + 1
      inDegreeMap[e.target_node_uuid] = (inDegreeMap[e.target_node_uuid] || 0) + 1
    }
  })
  nodes.forEach(n => {
    n._inDegree = inDegreeMap[n.id] || 0
    n._outDegree = outDegreeMap[n.id] || 0
    // Simple influence proxy: normalize degree centrality to 0-10 scale
    const totalDegree = n._inDegree + n._outDegree
    if (totalDegree > 0) {
      // Cap at 10 — top 10% nodes get >= 9
      const maxDeg = Math.max(...nodes.map(nd => (inDegreeMap[nd.id] || 0) + (outDegreeMap[nd.id] || 0)))
      n._influenceWeight = maxDeg > 0 ? Math.min(10, (totalDegree / maxDeg) * 10) : 5.5
    }
  })

  // 处理边数据
  const edgePairCount = {}
  const selfLoopEdges = {}
  const tempEdges = edgesData
    .filter(e => nodeIds.has(e.source_node_uuid) && nodeIds.has(e.target_node_uuid))

  tempEdges.forEach(e => {
    if (e.source_node_uuid === e.target_node_uuid) {
      if (!selfLoopEdges[e.source_node_uuid]) {
        selfLoopEdges[e.source_node_uuid] = []
      }
      selfLoopEdges[e.source_node_uuid].push({
        ...e,
        source_name: nodeMap[e.source_node_uuid]?.name,
        target_name: nodeMap[e.target_node_uuid]?.name
      })
    } else {
      const pairKey = [e.source_node_uuid, e.target_node_uuid].sort().join('_')
      edgePairCount[pairKey] = (edgePairCount[pairKey] || 0) + 1
    }
  })

  const edgePairIndex = {}
  const processedSelfLoopNodes = new Set()

  const edges = []

  tempEdges.forEach(e => {
    const isSelfLoop = e.source_node_uuid === e.target_node_uuid

    if (isSelfLoop) {
      if (processedSelfLoopNodes.has(e.source_node_uuid)) return
      processedSelfLoopNodes.add(e.source_node_uuid)

      const allSelfLoops = selfLoopEdges[e.source_node_uuid]
      const nodeName = nodeMap[e.source_node_uuid]?.name || 'Unknown'

      edges.push({
        source: e.source_node_uuid,
        target: e.target_node_uuid,
        type: 'SELF_LOOP',
        name: `Self Relations (${allSelfLoops.length})`,
        curvature: 0,
        isSelfLoop: true,
        uuid: e.uuid,
        rawData: {
          isSelfLoopGroup: true,
          source_name: nodeName,
          target_name: nodeName,
          selfLoopCount: allSelfLoops.length,
          selfLoopEdges: allSelfLoops
        }
      })
      return
    }

    const pairKey = [e.source_node_uuid, e.target_node_uuid].sort().join('_')
    const totalCount = edgePairCount[pairKey]
    const currentIndex = edgePairIndex[pairKey] || 0
    edgePairIndex[pairKey] = currentIndex + 1

    const isReversed = e.source_node_uuid > e.target_node_uuid

    let curvature = 0
    if (totalCount > 1) {
      const curvatureRange = Math.min(1.2, 0.6 + totalCount * 0.15)
      curvature = ((currentIndex / (totalCount - 1)) - 0.5) * curvatureRange * 2
      if (isReversed) curvature = -curvature
    }

    edges.push({
      source: e.source_node_uuid,
      target: e.target_node_uuid,
      type: e.fact_type || e.name || 'RELATED',
      name: e.name || e.fact_type || 'RELATED',
      curvature,
      isSelfLoop: false,
      pairIndex: currentIndex,
      pairTotal: totalCount,
      uuid: e.uuid,
      rawData: {
        ...e,
        source_name: nodeMap[e.source_node_uuid]?.name,
        target_name: nodeMap[e.target_node_uuid]?.name
      }
    })
  })

  // Simulation
  const simulation = d3.forceSimulation(nodes)
    .force('link', d3.forceLink(edges).id(d => d.id).distance(d => {
      const baseDistance = 150
      const edgeCount = d.pairTotal || 1
      return baseDistance + (edgeCount - 1) * 50
    }))
    .force('charge', d3.forceManyBody().strength(-400))
    .force('center', d3.forceCenter(width / 2, height / 2))
    .force('collide', d3.forceCollide(50))
    .force('x', d3.forceX(width / 2).strength(0.04))
    .force('y', d3.forceY(height / 2).strength(0.04))

  currentSimulation = simulation

  const g = svg.append('g')

  svg.call(d3.zoom().extent([[0, 0], [width, height]]).scaleExtent([0.1, 4]).on('zoom', (event) => {
    g.attr('transform', event.transform)
  }))

  // ============== Community Zones (Pillar 2) ==============
  // Simple community detection: group nodes by their most-connected neighbor's community
  // Using a greedy label propagation approximation based on node type
  const communityGroup = g.append('g').attr('class', 'communities')

  // Build community map by entity type (simplified grouping)
  const communityMap = {}
  const typeToComm = {}
  let commId = 0
  nodes.forEach(n => {
    if (typeToComm[n.type] === undefined) {
      typeToComm[n.type] = commId++
    }
    n._community = typeToComm[n.type]
    communityMap[n.id] = n._community
  })

  // We'll draw community ellipses after simulation stabilizes; use placeholders for now
  // that get updated in the tick function
  const communityColors = [
    'rgba(231,76,60,0.06)', 'rgba(41,128,185,0.06)', 'rgba(142,68,173,0.06)',
    'rgba(26,188,156,0.06)', 'rgba(230,126,34,0.06)', 'rgba(52,152,219,0.06)',
    'rgba(39,174,96,0.06)', 'rgba(243,156,18,0.06)', 'rgba(192,57,43,0.06)',
    'rgba(22,160,133,0.06)'
  ]

  // Links group
  const linkGroup = g.append('g').attr('class', 'links')

  const getLinkPath = (d) => {
    const sx = d.source.x, sy = d.source.y
    const tx = d.target.x, ty = d.target.y

    if (d.isSelfLoop) {
      const loopRadius = 30
      const x1 = sx + 8
      const y1 = sy - 4
      const x2 = sx + 8
      const y2 = sy + 4
      return `M${x1},${y1} A${loopRadius},${loopRadius} 0 1,1 ${x2},${y2}`
    }

    if (d.curvature === 0) {
      return `M${sx},${sy} L${tx},${ty}`
    }

    const dx = tx - sx, dy = ty - sy
    const dist = Math.sqrt(dx * dx + dy * dy)
    const pairTotal = d.pairTotal || 1
    const offsetRatio = 0.25 + pairTotal * 0.05
    const baseOffset = Math.max(35, dist * offsetRatio)
    const offsetX = -dy / dist * d.curvature * baseOffset
    const offsetY = dx / dist * d.curvature * baseOffset
    const cx = (sx + tx) / 2 + offsetX
    const cy = (sy + ty) / 2 + offsetY

    return `M${sx},${sy} Q${cx},${cy} ${tx},${ty}`
  }

  const getLinkMidpoint = (d) => {
    const sx = d.source.x, sy = d.source.y
    const tx = d.target.x, ty = d.target.y

    if (d.isSelfLoop) {
      return { x: sx + 70, y: sy }
    }

    if (d.curvature === 0) {
      return { x: (sx + tx) / 2, y: (sy + ty) / 2 }
    }

    const dx = tx - sx, dy = ty - sy
    const dist = Math.sqrt(dx * dx + dy * dy)
    const pairTotal = d.pairTotal || 1
    const offsetRatio = 0.25 + pairTotal * 0.05
    const baseOffset = Math.max(35, dist * offsetRatio)
    const offsetX = -dy / dist * d.curvature * baseOffset
    const offsetY = dx / dist * d.curvature * baseOffset
    const cx = (sx + tx) / 2 + offsetX
    const cy = (sy + ty) / 2 + offsetY

    const midX = 0.25 * sx + 0.5 * cx + 0.25 * tx
    const midY = 0.25 * sy + 0.5 * cy + 0.25 * ty

    return { x: midX, y: midY }
  }

  // Draw links (Pillar 2: apply edge styles)
  const link = linkGroup.selectAll('path.link-path')
    .data(edges)
    .enter().append('path')
    .attr('class', 'link-path')
    .attr('stroke', d => {
      const style = getEdgeStyle(d.rawData || {})
      return style.color || '#C0C0C0'
    })
    .attr('stroke-width', 1.5)
    .attr('stroke-dasharray', d => {
      const style = getEdgeStyle(d.rawData || {})
      return style.dashArray || null
    })
    .attr('stroke-opacity', d => {
      const style = getEdgeStyle(d.rawData || {})
      return style.opacity
    })
    .attr('fill', 'none')
    .style('cursor', 'pointer')
    // Pillar 5: edge hover tooltip
    .on('mouseenter', (event, d) => {
      const fact = d.rawData?.fact || d.name || ''
      if (!fact) return
      if (edgeTooltip) edgeTooltip.remove()
      edgeTooltip = d3.select('body').append('div')
        .attr('class', 'edge-tooltip')
        .style('position', 'absolute')
        .style('background', '#1a1a2e')
        .style('color', '#e0e0e0')
        .style('padding', '8px 12px')
        .style('border-radius', '6px')
        .style('font-size', '12px')
        .style('max-width', '300px')
        .style('pointer-events', 'none')
        .style('z-index', '9999')
        .style('left', `${event.pageX + 10}px`)
        .style('top', `${event.pageY - 20}px`)
        .text(fact)
    })
    .on('mousemove', (event) => {
      if (edgeTooltip) {
        edgeTooltip
          .style('left', `${event.pageX + 10}px`)
          .style('top', `${event.pageY - 20}px`)
      }
    })
    .on('mouseleave', () => {
      if (edgeTooltip) {
        edgeTooltip.remove()
        edgeTooltip = null
      }
    })
    .on('click', (event, d) => {
      event.stopPropagation()
      linkGroup.selectAll('path.link-path').attr('stroke', e => {
        const style = getEdgeStyle(e.rawData || {})
        return style.color || '#C0C0C0'
      }).attr('stroke-width', 1.5)
      linkLabelBg.attr('fill', 'rgba(255,255,255,0.95)')
      linkLabels.attr('fill', '#666')
      d3.select(event.target).attr('stroke', '#3498db').attr('stroke-width', 3)

      selectedItem.value = {
        type: 'edge',
        data: d.rawData
      }
    })

  // Link labels background
  const linkLabelBg = linkGroup.selectAll('rect')
    .data(edges)
    .enter().append('rect')
    .attr('fill', 'rgba(255,255,255,0.95)')
    .attr('rx', 3)
    .attr('ry', 3)
    .style('cursor', 'pointer')
    .style('pointer-events', 'all')
    .style('display', showEdgeLabels.value ? 'block' : 'none')
    .on('click', (event, d) => {
      event.stopPropagation()
      linkGroup.selectAll('path.link-path').attr('stroke', e => {
        const style = getEdgeStyle(e.rawData || {})
        return style.color || '#C0C0C0'
      }).attr('stroke-width', 1.5)
      linkLabelBg.attr('fill', 'rgba(255,255,255,0.95)')
      linkLabels.attr('fill', '#666')
      link.filter(l => l === d).attr('stroke', '#3498db').attr('stroke-width', 3)
      d3.select(event.target).attr('fill', 'rgba(52, 152, 219, 0.1)')

      selectedItem.value = {
        type: 'edge',
        data: d.rawData
      }
    })

  // Link labels (existing edge labels)
  const linkLabels = linkGroup.selectAll('text.link-label')
    .data(edges)
    .enter().append('text')
    .attr('class', 'link-label')
    .text(d => d.name)
    .attr('font-size', '9px')
    .attr('fill', '#666')
    .attr('text-anchor', 'middle')
    .attr('dominant-baseline', 'middle')
    .style('cursor', 'pointer')
    .style('pointer-events', 'all')
    .style('font-family', 'system-ui, sans-serif')
    .style('display', showEdgeLabels.value ? 'block' : 'none')
    .on('click', (event, d) => {
      event.stopPropagation()
      linkGroup.selectAll('path.link-path').attr('stroke', e => {
        const style = getEdgeStyle(e.rawData || {})
        return style.color || '#C0C0C0'
      }).attr('stroke-width', 1.5)
      linkLabelBg.attr('fill', 'rgba(255,255,255,0.95)')
      linkLabels.attr('fill', '#666')
      link.filter(l => l === d).attr('stroke', '#3498db').attr('stroke-width', 3)
      d3.select(event.target).attr('fill', '#3498db')

      selectedItem.value = {
        type: 'edge',
        data: d.rawData
      }
    })

  // Pillar 10: Proposition mode edge verb labels
  const edgeVerbLabels = linkGroup.selectAll('text.edge-label')
    .data(edges)
    .enter().append('text')
    .attr('class', 'edge-label')
    .style('font-size', '9px')
    .style('fill', '#9CA3AF')
    .style('text-anchor', 'middle')
    .style('dominant-baseline', 'middle')
    .style('pointer-events', 'none')
    .style('font-style', 'italic')
    .style('display', viewMode.value === 'proposition' ? null : 'none')
    .text(d => getEdgeVerb(d.name || ''))

  edgeLabelsRef = edgeVerbLabels

  linkLabelsRef = linkLabels
  linkLabelBgRef = linkLabelBg

  // Nodes group
  const nodeGroup = g.append('g').attr('class', 'nodes')

  // Pillar 2: Use path elements with shape based on entity type
  const node = nodeGroup.selectAll('path.node-shape')
    .data(nodes)
    .enter().append('path')
    .attr('class', 'node-shape')
    .attr('d', d => getNodePath(d.type, d._influenceWeight))
    .attr('fill', d => getNodeColor(d.type, d._influenceWeight))
    .attr('stroke', '#fff')
    .attr('stroke-width', 2.5)
    .style('cursor', 'pointer')
    .call(d3.drag()
      .on('start', (event, d) => {
        d.fx = d.x
        d.fy = d.y
        d._dragStartX = event.x
        d._dragStartY = event.y
        d._isDragging = false
      })
      .on('drag', (event, d) => {
        const dx = event.x - d._dragStartX
        const dy = event.y - d._dragStartY
        const distance = Math.sqrt(dx * dx + dy * dy)

        if (!d._isDragging && distance > 3) {
          d._isDragging = true
          simulation.alphaTarget(0.3).restart()
        }

        if (d._isDragging) {
          d.fx = event.x
          d.fy = event.y
        }
      })
      .on('end', (event, d) => {
        if (d._isDragging) {
          simulation.alphaTarget(0)
        }
        d.fx = null
        d.fy = null
        d._isDragging = false
      })
    )
    // Pillar 5: node click emits node-selected
    .on('click', (event, d) => {
      event.stopPropagation()
      // Reset all node styles
      node.attr('stroke', '#fff').attr('stroke-width', 2.5)
      linkGroup.selectAll('path.link-path').attr('stroke', e => {
        const style = getEdgeStyle(e.rawData || {})
        return style.color || '#C0C0C0'
      }).attr('stroke-width', 1.5)
      // Highlight selected node
      d3.select(event.target).attr('stroke', '#E91E63').attr('stroke-width', 4)
      // Highlight connected edges
      link.filter(l => l.source.id === d.id || l.target.id === d.id)
        .attr('stroke', '#E91E63')
        .attr('stroke-width', 2.5)

      // Existing detail panel
      selectedItem.value = {
        type: 'node',
        data: d.rawData,
        entityType: d.type,
        color: getNodeColor(d.type, d._influenceWeight)
      }

      // Pillar 5: Node inspector sidebar + emit
      const entityType = (d.labels || []).find(l => l !== 'Entity') || d.type || 'Unknown'
      const nodeInfo = {
        nodeId: d.id,
        nodeName: d.name || d.rawData?.summary || 'Unknown',
        entityType,
        influenceWeight: d._influenceWeight,
        community: d._community,
        inDegree: d._inDegree || 0,
        outDegree: d._outDegree || 0,
      }
      selectedNode.value = nodeInfo
      emit('node-selected', nodeInfo)
    })
    .on('mouseenter', (event, d) => {
      if (!selectedItem.value || selectedItem.value.data?.uuid !== d.rawData.uuid) {
        d3.select(event.target).attr('stroke', '#333').attr('stroke-width', 3)
      }
    })
    .on('mouseleave', (event, d) => {
      if (!selectedItem.value || selectedItem.value.data?.uuid !== d.rawData.uuid) {
        d3.select(event.target).attr('stroke', '#fff').attr('stroke-width', 2.5)
      }
    })

  // Node Labels
  const nodeLabels = nodeGroup.selectAll('text.node-label')
    .data(nodes)
    .enter().append('text')
    .attr('class', 'node-label')
    .text(d => d.name.length > 8 ? d.name.substring(0, 8) + '…' : d.name)
    .attr('font-size', '11px')
    .attr('fill', '#333')
    .attr('font-weight', '500')
    .attr('dx', d => getNodeRadius(d._influenceWeight, 12) + 4)
    .attr('dy', 4)
    .style('pointer-events', 'none')
    .style('font-family', 'system-ui, sans-serif')

  simulation.on('tick', () => {
    link.attr('d', d => getLinkPath(d))

    linkLabels.each(function(d) {
      const mid = getLinkMidpoint(d)
      d3.select(this)
        .attr('x', mid.x)
        .attr('y', mid.y)
        .attr('transform', '')
    })

    linkLabelBg.each(function(d, i) {
      const mid = getLinkMidpoint(d)
      const textEl = linkLabels.nodes()[i]
      const bbox = textEl.getBBox()
      d3.select(this)
        .attr('x', mid.x - bbox.width / 2 - 4)
        .attr('y', mid.y - bbox.height / 2 - 2)
        .attr('width', bbox.width + 8)
        .attr('height', bbox.height + 4)
        .attr('transform', '')
    })

    // Pillar 10: update proposition mode label positions
    edgeVerbLabels.each(function(d) {
      const mid = getLinkMidpoint(d)
      d3.select(this)
        .attr('x', mid.x)
        .attr('y', mid.y + 10)
    })

    // Update node path transforms (D3 symbols are centered at 0,0)
    node.attr('transform', d => `translate(${d.x},${d.y})`)

    nodeLabels
      .attr('x', d => d.x)
      .attr('y', d => d.y)

    // Update community zone ellipses on each tick
    // Draw per-community convex hulls as background fills
    const commNodes = {}
    nodes.forEach(n => {
      const c = n._community
      if (c === undefined || c === null) return
      if (!commNodes[c]) commNodes[c] = []
      commNodes[c].push([n.x || 0, n.y || 0])
    })

    communityGroup.selectAll('ellipse.comm-zone').remove()
    Object.entries(commNodes).forEach(([commIdStr, pts]) => {
      if (pts.length < 2) return
      const cId = parseInt(commIdStr)
      const xs = pts.map(p => p[0])
      const ys = pts.map(p => p[1])
      const cx = xs.reduce((a, b) => a + b, 0) / xs.length
      const cy = ys.reduce((a, b) => a + b, 0) / ys.length
      const rx = Math.max(30, (Math.max(...xs) - Math.min(...xs)) / 2 + 30)
      const ry = Math.max(30, (Math.max(...ys) - Math.min(...ys)) / 2 + 30)

      communityGroup.append('ellipse')
        .attr('class', 'comm-zone')
        .attr('cx', cx)
        .attr('cy', cy)
        .attr('rx', rx)
        .attr('ry', ry)
        .attr('fill', communityColors[cId % communityColors.length])
        .attr('stroke', 'none')
    })
  })

  // Click background to deselect
  svg.on('click', () => {
    selectedItem.value = null
    selectedNode.value = null
    node.attr('stroke', '#fff').attr('stroke-width', 2.5)
    linkGroup.selectAll('path.link-path').attr('stroke', e => {
      const style = getEdgeStyle(e.rawData || {})
      return style.color || '#C0C0C0'
    }).attr('stroke-width', 1.5)
    linkLabelBg.attr('fill', 'rgba(255,255,255,0.95)')
    linkLabels.attr('fill', '#666')
  })
}

watch(() => props.graphData, () => {
  nextTick(renderGraph)
}, { deep: true })

// Pillar 10: watcher for viewMode
watch(viewMode, (newMode) => {
  if (edgeLabelsRef) {
    edgeLabelsRef.style('display', newMode === 'proposition' ? null : 'none')
  }
})

// Watch showEdgeLabels toggle
watch(showEdgeLabels, (newVal) => {
  if (linkLabelsRef) {
    linkLabelsRef.style('display', newVal ? 'block' : 'none')
  }
  if (linkLabelBgRef) {
    linkLabelBgRef.style('display', newVal ? 'block' : 'none')
  }
})

const handleResize = () => {
  nextTick(renderGraph)
}

onMounted(() => {
  window.addEventListener('resize', handleResize)
})

onUnmounted(() => {
  window.removeEventListener('resize', handleResize)
  if (currentSimulation) {
    currentSimulation.stop()
  }
  // Clean up any dangling tooltip
  if (edgeTooltip) {
    edgeTooltip.remove()
    edgeTooltip = null
  }
})
</script>

<style scoped>
.graph-panel {
  position: relative;
  width: 100%;
  height: 100%;
  background-color: #FAFAFA;
  background-image: radial-gradient(#D0D0D0 1.5px, transparent 1.5px);
  background-size: 24px 24px;
  overflow: hidden;
}

.panel-header {
  position: absolute;
  top: 0;
  left: 0;
  right: 0;
  padding: 16px 20px;
  z-index: 10;
  display: flex;
  justify-content: space-between;
  align-items: center;
  background: linear-gradient(to bottom, rgba(255,255,255,0.95), rgba(255,255,255,0));
  pointer-events: none;
}

.panel-title {
  font-size: 14px;
  font-weight: 600;
  color: #333;
  pointer-events: auto;
}

.header-tools {
  pointer-events: auto;
  display: flex;
  gap: 10px;
  align-items: center;
}

.tool-btn {
  height: 32px;
  padding: 0 12px;
  border: 1px solid #E0E0E0;
  background: #FFF;
  border-radius: 6px;
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  cursor: pointer;
  color: #666;
  transition: all 0.2s;
  box-shadow: 0 2px 4px rgba(0,0,0,0.02);
  font-size: 13px;
}

.tool-btn:hover {
  background: #F5F5F5;
  color: #000;
  border-color: #CCC;
}

.tool-btn .btn-text {
  font-size: 12px;
}

.icon-refresh.spinning {
  animation: spin 1s linear infinite;
}

@keyframes spin { from { transform: rotate(0deg); } to { transform: rotate(360deg); } }

.graph-container {
  width: 100%;
  height: 100%;
}

.graph-view, .graph-svg {
  width: 100%;
  height: 100%;
  display: block;
}

.graph-state {
  position: absolute;
  top: 50%;
  left: 50%;
  transform: translate(-50%, -50%);
  text-align: center;
  color: #999;
}

.empty-icon {
  font-size: 48px;
  margin-bottom: 16px;
  opacity: 0.2;
}

/* Edge Labels Toggle - Top Right */
.edge-labels-toggle {
  position: absolute;
  top: 60px;
  right: 20px;
  display: flex;
  align-items: center;
  gap: 10px;
  background: #FFF;
  padding: 8px 14px;
  border-radius: 20px;
  border: 1px solid #E0E0E0;
  box-shadow: 0 2px 8px rgba(0,0,0,0.04);
  z-index: 10;
}

.toggle-switch {
  position: relative;
  display: inline-block;
  width: 40px;
  height: 22px;
}

.toggle-switch input {
  opacity: 0;
  width: 0;
  height: 0;
}

.slider {
  position: absolute;
  cursor: pointer;
  top: 0;
  left: 0;
  right: 0;
  bottom: 0;
  background-color: #E0E0E0;
  border-radius: 22px;
  transition: 0.3s;
}

.slider:before {
  position: absolute;
  content: "";
  height: 16px;
  width: 16px;
  left: 3px;
  bottom: 3px;
  background-color: white;
  border-radius: 50%;
  transition: 0.3s;
}

input:checked + .slider {
  background-color: #7B2D8E;
}

input:checked + .slider:before {
  transform: translateX(18px);
}

.toggle-label {
  font-size: 12px;
  color: #666;
}

/* Detail Panel - Right Side */
.detail-panel {
  position: absolute;
  top: 60px;
  right: 20px;
  width: 320px;
  max-height: calc(100% - 100px);
  background: #FFF;
  border: 1px solid #EAEAEA;
  border-radius: 10px;
  box-shadow: 0 8px 32px rgba(0,0,0,0.1);
  overflow: hidden;
  font-family: 'Noto Sans SC', system-ui, sans-serif;
  font-size: 13px;
  z-index: 20;
  display: flex;
  flex-direction: column;
}

.detail-panel-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 14px 16px;
  background: #FAFAFA;
  border-bottom: 1px solid #EEE;
  flex-shrink: 0;
}

.detail-title {
  font-weight: 600;
  color: #333;
  font-size: 14px;
}

.detail-type-badge {
  padding: 4px 10px;
  border-radius: 12px;
  font-size: 11px;
  font-weight: 500;
  margin-left: auto;
  margin-right: 12px;
}

.detail-close {
  background: none;
  border: none;
  font-size: 20px;
  cursor: pointer;
  color: #999;
  line-height: 1;
  padding: 0;
  transition: color 0.2s;
}

.detail-close:hover {
  color: #333;
}

.detail-content {
  padding: 16px;
  overflow-y: auto;
  flex: 1;
}

.detail-row {
  margin-bottom: 12px;
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
}

.detail-label {
  color: #888;
  font-size: 12px;
  font-weight: 500;
  min-width: 80px;
}

.detail-value {
  color: #333;
  flex: 1;
  word-break: break-word;
}

.detail-value.uuid-text {
  font-family: 'JetBrains Mono', monospace;
  font-size: 11px;
  color: #666;
}

.detail-value.fact-text {
  line-height: 1.5;
  color: #444;
}

.detail-section {
  margin-top: 16px;
  padding-top: 14px;
  border-top: 1px solid #F0F0F0;
}

.section-title {
  font-size: 12px;
  font-weight: 600;
  color: #666;
  margin-bottom: 10px;
}

.properties-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.property-item {
  display: flex;
  gap: 8px;
}

.property-key {
  color: #888;
  font-weight: 500;
  min-width: 90px;
}

.property-value {
  color: #333;
  flex: 1;
}

.summary-text {
  line-height: 1.6;
  color: #444;
  font-size: 12px;
}

.labels-list {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.label-tag {
  display: inline-block;
  padding: 4px 12px;
  background: #F5F5F5;
  border: 1px solid #E0E0E0;
  border-radius: 16px;
  font-size: 11px;
  color: #555;
}

.episodes-list {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.episode-tag {
  display: inline-block;
  padding: 6px 10px;
  background: #F8F8F8;
  border: 1px solid #E8E8E8;
  border-radius: 6px;
  font-family: 'JetBrains Mono', monospace;
  font-size: 10px;
  color: #666;
  word-break: break-all;
}

/* Edge relation header */
.edge-relation-header {
  background: #F8F8F8;
  padding: 12px;
  border-radius: 8px;
  margin-bottom: 16px;
  font-size: 13px;
  font-weight: 500;
  color: #333;
  line-height: 1.5;
  word-break: break-word;
}

/* Building hint */
.graph-building-hint {
  position: absolute;
  bottom: 160px;
  left: 50%;
  transform: translateX(-50%);
  background: rgba(0, 0, 0, 0.65);
  backdrop-filter: blur(8px);
  color: #fff;
  padding: 10px 20px;
  border-radius: 30px;
  font-size: 13px;
  display: flex;
  align-items: center;
  gap: 10px;
  box-shadow: 0 4px 20px rgba(0, 0, 0, 0.15);
  border: 1px solid rgba(255, 255, 255, 0.1);
  font-weight: 500;
  letter-spacing: 0.5px;
  z-index: 100;
}

.memory-icon-wrapper {
  display: flex;
  align-items: center;
  justify-content: center;
  animation: breathe 2s ease-in-out infinite;
}

.memory-icon {
  width: 18px;
  height: 18px;
  color: #4CAF50;
}

@keyframes breathe {
  0%, 100% { opacity: 0.7; transform: scale(1); filter: drop-shadow(0 0 2px rgba(76, 175, 80, 0.3)); }
  50% { opacity: 1; transform: scale(1.15); filter: drop-shadow(0 0 8px rgba(76, 175, 80, 0.6)); }
}

.graph-building-hint.finished-hint {
  background: rgba(0, 0, 0, 0.65);
  border: 1px solid rgba(255, 255, 255, 0.1);
}

.finished-hint .hint-icon-wrapper {
  display: flex;
  align-items: center;
  justify-content: center;
}

.finished-hint .hint-icon {
  width: 18px;
  height: 18px;
  color: #FFF;
}

.finished-hint .hint-text {
  flex: 1;
  white-space: nowrap;
}

.hint-close-btn {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 22px;
  height: 22px;
  background: rgba(255, 255, 255, 0.2);
  border: none;
  border-radius: 50%;
  cursor: pointer;
  color: #FFF;
  transition: all 0.2s;
  margin-left: 8px;
  flex-shrink: 0;
}

.hint-close-btn:hover {
  background: rgba(255, 255, 255, 0.35);
  transform: scale(1.1);
}

/* Loading spinner */
.loading-spinner {
  width: 40px;
  height: 40px;
  border: 3px solid #E0E0E0;
  border-top-color: #7B2D8E;
  border-radius: 50%;
  animation: spin 1s linear infinite;
  margin: 0 auto 16px;
}

/* Self-loop styles */
.self-loop-header {
  display: flex;
  align-items: center;
  gap: 8px;
  background: linear-gradient(135deg, #E8F5E9 0%, #F1F8E9 100%);
  border: 1px solid #C8E6C9;
}

.self-loop-count {
  margin-left: auto;
  font-size: 11px;
  color: #666;
  background: rgba(255,255,255,0.8);
  padding: 2px 8px;
  border-radius: 10px;
}

.self-loop-list {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.self-loop-item {
  background: #FAFAFA;
  border: 1px solid #EAEAEA;
  border-radius: 8px;
}

.self-loop-item-header {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 10px 12px;
  background: #F5F5F5;
  cursor: pointer;
  transition: background 0.2s;
}

.self-loop-item-header:hover {
  background: #EEEEEE;
}

.self-loop-item.expanded .self-loop-item-header {
  background: #E8E8E8;
}

.self-loop-index {
  font-size: 10px;
  font-weight: 600;
  color: #888;
  background: #E0E0E0;
  padding: 2px 6px;
  border-radius: 4px;
}

.self-loop-name {
  font-size: 12px;
  font-weight: 500;
  color: #333;
  flex: 1;
}

.self-loop-toggle {
  width: 20px;
  height: 20px;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 14px;
  font-weight: 600;
  color: #888;
  background: #E0E0E0;
  border-radius: 4px;
  transition: all 0.2s;
}

.self-loop-item.expanded .self-loop-toggle {
  background: #D0D0D0;
  color: #666;
}

.self-loop-item-content {
  padding: 12px;
  border-top: 1px solid #EAEAEA;
}

.self-loop-item-content .detail-row {
  margin-bottom: 8px;
}

.self-loop-item-content .detail-label {
  font-size: 11px;
  min-width: 60px;
}

.self-loop-item-content .detail-value {
  font-size: 12px;
}

.self-loop-episodes {
  margin-top: 8px;
}

.episodes-list.compact {
  flex-direction: row;
  flex-wrap: wrap;
  gap: 4px;
}

.episode-tag.small {
  padding: 3px 6px;
  font-size: 9px;
}

/* ===== Pillar 2: View Mode Toggle ===== */
.view-mode-toggle {
  display: flex;
  gap: 4px;
  margin-right: 8px;
}

.mode-btn {
  padding: 4px 10px;
  font-size: 11px;
  background: #1a1a2e;
  border: 1px solid #2a2a4a;
  color: #9CA3AF;
  border-radius: 4px;
  cursor: pointer;
}

.mode-btn.active {
  background: #2a2a4a;
  color: #e0e0e0;
  border-color: #6B7280;
}

/* ===== Pillar 4: Temporal Controls ===== */
.temporal-controls {
  position: absolute;
  top: 56px;
  left: 0;
  right: 0;
  padding: 8px 12px;
  background: rgba(255, 255, 255, 0.92);
  border-bottom: 1px solid #E0E0E0;
  display: flex;
  flex-direction: column;
  gap: 6px;
  z-index: 9;
  backdrop-filter: blur(4px);
}

.temporal-slider-row {
  display: flex;
  align-items: center;
  gap: 8px;
}

.temporal-label { font-size: 11px; color: #9CA3AF; min-width: 65px; }
.temporal-slider { flex: 1; accent-color: #6366f1; }
.temporal-time { font-size: 11px; color: #333; min-width: 90px; text-align: right; }
.temporal-toggles { display: flex; gap: 4px; }

.toggle-btn {
  padding: 3px 8px;
  font-size: 10px;
  background: #F5F5F5;
  border: 1px solid #E0E0E0;
  color: #666;
  border-radius: 4px;
  cursor: pointer;
  transition: all 0.15s;
}

.toggle-btn.active {
  background: #EEE;
  color: #333;
  border-color: #999;
  font-weight: 600;
}

.animate-btn { margin-left: auto; }

/* ===== Pillar 5: Node Inspector ===== */
.node-inspector {
  position: absolute;
  top: 60px;
  right: 12px;
  background: rgba(15, 15, 30, 0.95);
  border: 1px solid #2a2a4a;
  border-radius: 8px;
  width: 220px;
  z-index: 200;
  color: #e0e0e0;
}

.inspector-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 8px 12px;
  border-bottom: 1px solid #2a2a4a;
  font-weight: 600;
  font-size: 12px;
  gap: 8px;
}

.inspector-title {
  flex: 1;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.inspector-body { padding: 8px 12px; }

.inspector-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 6px;
  font-size: 11px;
}

.inspector-row .label { color: #6B7280; }
.inspector-row .value { color: #e0e0e0; font-weight: 500; }

.entity-badge {
  background: #1a1a4a;
  border: 1px solid #4a4a8a;
  border-radius: 3px;
  padding: 1px 5px;
  font-size: 10px;
  color: #a78bfa;
}

.close-btn {
  background: none;
  border: none;
  color: #6B7280;
  cursor: pointer;
  padding: 0;
  font-size: 14px;
  flex-shrink: 0;
}

.close-btn:hover { color: #e0e0e0; }
</style>
