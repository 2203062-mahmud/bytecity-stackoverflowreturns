<script setup lang="ts">
import { useId } from 'vue'
import { useTheme, type ThemeChoice } from '@/composables/useTheme'

const CHOICES: [ThemeChoice, string][] = [['light', 'Light'], ['dark', 'Dark'], ['system', 'System']]
const { choice, chooseTheme } = useTheme()
const name = useId()
</script>

<template>
  <fieldset>
    <legend class="muted">Theme</legend>
    <div class="choices">
      <label v-for="[value, text] in CHOICES" :key="value">
        <input class="unseen" type="radio" :name="name" :value="value" :checked="choice === value" @change="chooseTheme(value)" />
        <span>{{ text }}</span>
      </label>
    </div>
  </fieldset>
</template>

<style scoped>
legend { margin-bottom: var(--space-4); font-size: var(--size-caption); }
.choices { display: inline-grid; grid-template-columns: repeat(3, minmax(5rem, 1fr)); border: 1px solid var(--outline); border-radius: var(--radius-control); }
label { position: relative; cursor: pointer; }
label + label { border-left: 1px solid var(--outline); }
span { display: grid; place-items: center; min-height: calc(var(--control-height) - 2px); padding-inline: var(--space-8); transition: background-color var(--motion); }
label:hover span { background: var(--hover); }
input:checked + span { background: var(--selected); color: var(--primary); font-weight: 600; }
input:focus-visible + span { outline: 2px solid var(--primary); outline-offset: 2px; }
</style>
