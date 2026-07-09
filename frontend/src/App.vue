<template>
  <div class="page" :class="{ 'page--training-full': route.path === '/child' }">
    <AppHeader v-if="route.path !== '/login'" />
    <p class="msg" v-if="message">{{ message }}</p>
    <RouterView />
  </div>
</template>

<script setup>
import { onMounted } from "vue";
import { RouterView, useRoute } from "vue-router";
import { setToken } from "./api";
import AppHeader from "./components/AppHeader.vue";
import { useAppState } from "./composables/useAppState";

const { message, token, loadMe } = useAppState();
const route = useRoute();

onMounted(async () => {
  if (token.value) {
    setToken(token.value);
    await loadMe();
  }
});
</script>
