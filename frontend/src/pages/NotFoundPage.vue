<script setup lang="ts">
import FrontDoor from '@/layouts/FrontDoor.vue'
</script>

<template>
  <FrontDoor>
    <hgroup>
      <h1>Page not found</h1>
      <p>Nothing lives at this address. Check it for a typing mistake.</p>
    </hgroup>
    <p><RouterLink to="/">Go to your start page</RouterLink></p>
  </FrontDoor>
</template>
