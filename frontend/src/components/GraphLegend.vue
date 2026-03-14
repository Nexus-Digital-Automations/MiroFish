<template>
  <div class="graph-legend" :class="{ collapsed: isCollapsed }">
    <div class="legend-header" @click="isCollapsed = !isCollapsed">
      <span class="legend-title">Legend</span>
      <span class="toggle-icon">{{ isCollapsed ? '&#9658;' : '&#9660;' }}</span>
    </div>
    <div v-if="!isCollapsed" class="legend-body">
      <!-- Node Shapes -->
      <div class="legend-section">
        <div class="section-title">Node Types</div>
        <div class="legend-item" v-for="item in nodeTypes" :key="item.label">
          <svg width="22" height="22" class="legend-shape">
            <g transform="translate(11,11)">
              <path :d="item.path" :fill="item.color" stroke="#fff" stroke-width="1"/>
            </g>
          </svg>
          <span class="legend-label">{{ item.label }}</span>
        </div>
      </div>
      <!-- Node Sizes -->
      <div class="legend-section">
        <div class="section-title">Influence Tiers (PageRank)</div>
        <div class="legend-item" v-for="tier in influenceTiers" :key="tier.label">
          <svg :width="tier.size * 2 + 4" :height="tier.size * 2 + 4" class="legend-shape">
            <circle
              :cx="tier.size + 2"
              :cy="tier.size + 2"
              :r="tier.size"
              fill="#7F8C8D"
              stroke="#fff"
              stroke-width="1"
            />
          </svg>
          <span class="legend-label">{{ tier.label }}</span>
        </div>
      </div>
      <!-- Edge Styles -->
      <div class="legend-section">
        <div class="section-title">Edge States</div>
        <div class="legend-item" v-for="edge in edgeStyles" :key="edge.label">
          <svg width="32" height="14" class="legend-shape">
            <line
              x1="0" y1="7" x2="32" y2="7"
              :stroke-dasharray="edge.dashArray || ''"
              :stroke-opacity="edge.opacity"
              stroke="#9CA3AF"
              stroke-width="2"
            />
          </svg>
          <span class="legend-label">{{ edge.label }}</span>
        </div>
      </div>
    </div>
  </div>
</template>

<script>
import * as d3 from 'd3'

export default {
  name: 'GraphLegend',
  data() {
    return {
      isCollapsed: false,
      nodeTypes: [
        {
          label: 'Person / Individual',
          color: '#E74C3C',
          path: d3.symbol().type(d3.symbolCircle).size(150)()
        },
        {
          label: 'Organization / Institution',
          color: '#2980B9',
          path: d3.symbol().type(d3.symbolSquare).size(150)()
        },
        {
          label: 'Government Agency',
          color: '#1A5276',
          path: d3.symbol().type(d3.symbolTriangle).size(150)()
        },
        {
          label: 'Media / Journalist',
          color: '#5DADE2',
          path: d3.symbol().type(d3.symbolWye).size(150)()
        },
        {
          label: 'High Influence (Top 10%)',
          color: '#D4AC0D',
          path: d3.symbol().type(d3.symbolStar).size(150)()
        },
      ],
      influenceTiers: [
        { label: 'Tier 4 (weight >= 9)', size: 11 },
        { label: 'Tier 3 (weight >= 6)', size: 7 },
        { label: 'Tier 2 (weight >= 3)', size: 5 },
        { label: 'Tier 1 (weight < 3)',  size: 3 },
      ],
      edgeStyles: [
        { label: 'Active',      dashArray: null,  opacity: 0.8 },
        { label: 'Invalidated', dashArray: '6,3', opacity: 0.5 },
        { label: 'Expired',     dashArray: '2,2', opacity: 0.3 },
      ],
    }
  }
}
</script>

<style scoped>
.graph-legend {
  position: absolute;
  bottom: 16px;
  left: 16px;
  background: rgba(255, 255, 255, 0.96);
  border: 1px solid #EAEAEA;
  border-radius: 8px;
  color: #333;
  font-size: 11px;
  min-width: 190px;
  z-index: 100;
  box-shadow: 0 4px 16px rgba(0, 0, 0, 0.08);
}

.legend-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 8px 12px;
  cursor: pointer;
  border-bottom: 1px solid #EAEAEA;
  user-select: none;
}

.legend-title {
  font-weight: 600;
  font-size: 12px;
  color: #E91E63;
  text-transform: uppercase;
  letter-spacing: 0.5px;
}

.toggle-icon {
  font-size: 10px;
  color: #999;
}

.legend-body {
  padding: 10px 12px;
}

.legend-section {
  margin-bottom: 12px;
}

.legend-section:last-child {
  margin-bottom: 0;
}

.section-title {
  font-size: 10px;
  color: #888;
  text-transform: uppercase;
  letter-spacing: 0.5px;
  margin-bottom: 6px;
  font-weight: 600;
}

.legend-item {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 5px;
}

.legend-item:last-child {
  margin-bottom: 0;
}

.legend-shape {
  flex-shrink: 0;
}

.legend-label {
  white-space: nowrap;
  color: #555;
  font-size: 11px;
}
</style>
