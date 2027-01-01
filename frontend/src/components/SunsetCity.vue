<script setup lang="ts">
import { computed, useId } from 'vue'

/**
 * The golden hour over Byte City. The drawing is wider than its view box, so it fills panels of any shape.
 * `halo` adds two flat rings of evening light around the sun.
 * `sunk` goes from 0, a whole sun, to 1, when it is gone. Until then a part of it always shows above the city.
 */
const { sunk = 0 } = defineProps<{ sunk?: number; halo?: boolean }>()

const SKYLINE = [
  // left, width, height
  [-800, 70, 90], [-730, 50, 140], [-680, 90, 60], [-590, 60, 160], [-530, 70, 100], [-460, 60, 50],
  [-400, 90, 70], [-310, 60, 130], [-250, 80, 90], [-170, 50, 170], [-120, 90, 110], [-30, 60, 200], [30, 70, 140],
  [100, 44, 236], [144, 66, 96], [210, 50, 54], [260, 120, 30], [380, 54, 72], [434, 60, 150], [494, 46, 260],
  [540, 74, 120], [614, 50, 190], [664, 90, 80], [754, 60, 150], [814, 90, 100], [904, 140, 60],
  [1044, 60, 120], [1104, 80, 80], [1184, 50, 170], [1234, 90, 100], [1324, 60, 140], [1384, 56, 70],
] as const
// Low houses on both sides, repeated until they fill the widest screen.
const SUBURB = [[80, 60], [50, 100], [90, 40], [60, 80], [110, 52], [46, 116], [84, 70]] as const // width, height
const suburbs = (from: number, to: number) => {
  let path = ''
  for (let left = from, index = 0; left < to; index += 1) {
    const [width, height] = SUBURB[index % SUBURB.length]!
    left = Math.min(to, left + width)
    path += `V ${500 - height} H ${left} `
  }
  return path
}
// One outline, because separate buildings would show thin gaps at some sizes.
const city = `M -2600 502 ${suburbs(-2600, -800)}${SKYLINE.map(([left, width, height]) => `V ${500 - height} H ${left + width}`).join(' ')} ${suburbs(1440, 3200)}V 502 Z`
const STRIPES = [[318, 6], [350, 9], [382, 13], [416, 17], [452, 22]] as const // top, height
const WATER = [[300, 524, 12], [190, 556, 11], [250, 588, 9], [120, 620, 8], [170, 650, 6], [70, 678, 5]] as const // width, top, height
const HORIZON = 500

const aboveWater = useId()
const drop = computed(() => `translateY(${sunk >= 1 ? 400 : sunk * 250}px)`)
/** The reflection gets narrower with the sun, and ends with it. */
const reflections = computed(() => (sunk >= 1 ? [] : WATER.map(([width, top, height]) => [width * (1 - sunk * 0.75), top, height] as const)))
</script>

<template>
  <svg viewBox="0 0 640 800" aria-hidden="true">
    <clipPath :id="aboveWater"><rect x="-400" y="-400" width="1440" :height="400 + HORIZON" /></clipPath>
    <g :clip-path="`url(#${aboveWater})`">
      <g class="moving" :style="{ transform: drop }">
        <template v-if="halo"><circle class="ring" cx="320" cy="300" r="390" /><circle class="ring" cx="320" cy="300" r="284" /></template>
        <circle class="sun" cx="320" cy="300" r="186" />
        <rect v-for="[top, height] in STRIPES" :key="top" class="sky" x="120" :y="top" width="400" :height="height" />
      </g>
    </g>
    <path class="city" :d="city" />
    <rect v-for="[width, top, height] in reflections" :key="top" class="sun" :x="320 - width / 2" :y="top" :width="width" :height="height" />
  </svg>
</template>

<style scoped>
svg { display: block; width: 100%; height: 100%; overflow: visible; }
.moving { transition: transform 1s ease-out; }
.sun { fill: var(--scene-sun); }
.ring { fill: var(--scene-sun); opacity: 0.16; }
.sky { fill: var(--scene-sky); }
.city { fill: var(--scene-city); }
</style>
