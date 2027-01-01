<script setup lang="ts">
import { computed, useId } from 'vue'
import { BANK_NAMES, type Label } from '@/lib/domain'
import { taka } from '@/lib/format'
import { ARROW_HEAD, CARD, drawMoneyMap, type PlacedNode } from '@/lib/moneyMap'
import type { MoneyMap } from '@/lib/types'

const props = defineProps<{ map: MoneyMap }>()
const drawing = computed(() => drawMoneyMap(props.map))
const arrowId = useId()

/** What happened to the stolen money at this stop. */
function linesOf(node: PlacedNode): Label[] {
  if (node.role === 'CASH') return [{ text: `${taka(node.received)} taken out`, tone: 'bad' }]
  if (node.role === 'VICTIM') return [{ text: `${taka(node.sent)} stolen`, tone: 'muted' }]
  if (node.role === 'MERCHANT') return [{ text: taka(node.received), tone: 'muted' }, { text: 'Honest shop', tone: 'muted' }]
  const notFrozen = node.stolen_left - node.frozen
  const lines: Label[] = []
  if (node.frozen > 0) lines.push({ text: `${taka(node.frozen)} frozen`, tone: 'good' })
  if (notFrozen > 0) lines.push({ text: `${taka(notFrozen)} not frozen`, tone: 'warn' })
  return lines.length ? lines : [{ text: 'Nothing left here', tone: 'muted' }]
}
const box = ({ x, y }: PlacedNode) => ({ left: `${x}px`, top: `${y}px`, width: `${CARD.width}px`, height: `${CARD.height}px` })
</script>

<template>
  <div class="scroll" tabindex="0" role="group" aria-label="Money map">
    <div class="money-map" :style="{ width: `${drawing.width}px`, height: `${drawing.height}px` }">
      <svg :width="drawing.width" :height="drawing.height" aria-hidden="true">
        <marker
          :id="arrowId" orient="auto" markerUnits="userSpaceOnUse" viewBox="0 0 10 16"
          refY="8" :markerWidth="ARROW_HEAD" markerHeight="16"
        >
          <path d="M 0 0 L 10 8 L 0 16 Z" />
        </marker>
        <path
          v-for="link in drawing.links" :key="`${link.from} ${link.to}`" class="arrow"
          :d="link.path" :stroke-width="link.thickness" :marker-end="`url(#${arrowId})`"
        />
      </svg>
      <ul>
        <li v-for="node in drawing.nodes" :key="node.id" :class="linesOf(node).at(-1)?.tone" :style="box(node)">
          <strong>{{ node.bank ? BANK_NAMES[node.bank] : node.label }}</strong>
          <span v-if="node.bank" class="soft">{{ node.label }}</span>
          <span v-for="line in linesOf(node)" :key="line.text" class="line" :class="line.tone">{{ line.text }}</span>
        </li>
      </ul>
      <p
        v-for="link in drawing.links" :key="`${link.from} ${link.to}`" class="amount"
        :style="{ left: `${link.label.x}px`, top: `${link.label.y}px` }"
      >
        {{ taka(link.amount) }}
      </p>
    </div>
  </div>
</template>
