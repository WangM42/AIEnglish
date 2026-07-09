<template>
  <Transition name="encourage">
    <div v-if="encourageVisible" class="encourage-overlay" @click="dismissEncourage">
      <div class="encourage-popup" @click.stop>
        <span class="encourage-emoji">{{ encourageEmoji }}</span>
        <h3 class="encourage-title">{{ encourageTitle }}</h3>
        <p class="encourage-detail">{{ encourageDetail }}</p>
        <button type="button" class="encourage-close" @click="dismissEncourage">💖 谢谢 AI 老师！</button>
      </div>
    </div>
  </Transition>
</template>

<script setup>
import { useEncourage } from "../composables/useEncourage";
const { encourageVisible, encourageEmoji, encourageTitle, encourageDetail, dismissEncourage } = useEncourage();
</script>
