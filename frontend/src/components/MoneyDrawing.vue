<script setup lang="ts">
import { useId } from 'vue'
import MoneyStop from './MoneyStop.vue'
import { shortTaka } from '@/lib/format'
import { ARROW_HEAD, CARD, type MoneyDrawing, type PlacedNode } from '@/lib/moneyMap'

defineProps<{ drawing: MoneyDrawing; isScrolled: boolean }>()
const arrowId = useId()
const place = ({ x, y }: PlacedNode) => ({ left: `${x}px`, top: `${y}px`, width: `${CARD.width}px` })
</script>

<template>
  <div class="window" :tabindex="isScrolled ? 0 : undefined" role="group" aria-label="Money map">
    <div class="money-map" :style="{ width: `${drawing.width}px`, height: `${drawing.height}px` }">
      <svg :width="drawing.width" :height="drawing.height" aria-hidden="true">
        <marker :id="arrowId" orient="auto" markerUnits="userSpaceOnUse" viewBox="0 0 10 16" refY="8" :markerWidth="ARROW_HEAD" markerHeight="16">
          <path d="M 0 0 L 10 8 L 0 16 Z" />
        </marker>
        <path
          v-for="link in drawing.links" :key="`${link.from} ${link.to}`" class="arrow"
          :d="link.path" :stroke-width="link.thickness" :marker-end="`url(#${arrowId})`"
        />
      </svg>
      <ul>
        <li v-for="node in drawing.nodes" :key="node.id" :style="place(node)"><MoneyStop :node="node" /></li>
      </ul>
      <p
        v-for="link in drawing.links" :key="`${link.from} ${link.to}`" class="amount"
        :style="{ left: `${link.label.x}px`, top: `${link.label.y}px` }"
      >
        {{ shortTaka(link.amount) }}
      </p>
    </div>
  </div>
</template>

<style scoped>
/* The space above is for the amounts over the first row of arrows. */
.window { overflow-x: auto; padding-top: var(--space-32); }
.money-map { position: relative; }
svg { position: absolute; inset: 0; overflow: visible; }
.arrow { fill: none; stroke: var(--outline); }
marker { fill: var(--outline); }
li { position: absolute; }
.amount { position: absolute; translate: -50% -50%; padding-inline: var(--space-4); background: var(--page); font-size: var(--size-small); font-weight: 600; font-variant-numeric: tabular-nums; white-space: nowrap; }
</style>
