<script setup lang="ts">
/** The golden hour over Byte City. The drawing is wider than its view box, so it fills panels of any shape. */
const SKYLINE = [
  // left, width, height
  [-800, 70, 90], [-730, 50, 140], [-680, 90, 60], [-590, 60, 160], [-530, 70, 100], [-460, 60, 50],
  [-400, 90, 70], [-310, 60, 130], [-250, 80, 90], [-170, 50, 170], [-120, 90, 110], [-30, 60, 200], [30, 70, 140],
  [100, 44, 236], [144, 66, 96], [210, 50, 54], [260, 120, 30], [380, 54, 72], [434, 60, 150], [494, 46, 260],
  [540, 74, 120], [614, 50, 190], [664, 90, 80], [754, 60, 150], [814, 90, 100], [904, 140, 60],
  [1044, 60, 120], [1104, 80, 80], [1184, 50, 170], [1234, 90, 100], [1324, 60, 140], [1384, 56, 70],
] as const
// One outline, because separate buildings would show thin gaps at some sizes.
const city = `M -800 502 ${SKYLINE.map(([left, width, height]) => `V ${500 - height} H ${left + width}`).join(' ')} V 502 Z`
const STRIPES = [[318, 6], [350, 9], [382, 13], [416, 17], [452, 22]] as const // top, height
const WATER = [[300, 524, 12], [190, 556, 11], [250, 588, 9], [120, 620, 8], [170, 650, 6], [70, 678, 5]] as const // width, top, height
</script>

<template>
  <svg viewBox="0 0 640 800" aria-hidden="true">
    <circle class="sun" cx="320" cy="300" r="186" />
    <rect v-for="[top, height] in STRIPES" :key="top" class="sky" x="120" :y="top" width="400" :height="height" />
    <path class="city" :d="city" />
    <rect v-for="[width, top, height] in WATER" :key="top" class="sun" :x="320 - width / 2" :y="top" :width="width" :height="height" />
  </svg>
</template>

<style scoped>
svg { display: block; width: 100%; height: 100%; overflow: visible; }
.sun { fill: var(--scene-sun); }
.sky { fill: var(--scene-sky); }
.city { fill: var(--scene-city); }
</style>
