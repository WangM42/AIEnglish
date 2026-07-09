<template>
  <header class="topbar app-header">
    <div class="header-brand">
      <h1>🎈 AI儿童英语 🌟</h1>
      <nav v-if="token" class="main-nav" aria-label="主导航">
        <template v-if="me.role === 'child'">
          <RouterLink to="/child" class="nav-link" active-class="nav-link-active">🗣️ 去对话</RouterLink>
          <RouterLink to="/pronunciation" class="nav-link" active-class="nav-link-active">🎤 练发音</RouterLink>
          <RouterLink to="/history" class="nav-link" active-class="nav-link-active">📚 成绩单</RouterLink>
          <RouterLink to="/child-tasks" class="nav-link" active-class="nav-link-active">🏆 我的任务</RouterLink>
          <RouterLink to="/child-rewards" class="nav-link" active-class="nav-link-active">💎 积分商店</RouterLink>
        </template>
        <template v-else-if="me.role === 'parent'">
          <RouterLink to="/parent" class="nav-link" active-class="nav-link-active">👨‍👩‍👧 儿童管理</RouterLink>
          <RouterLink to="/parent-tasks" class="nav-link" active-class="nav-link-active">📝 任务管理</RouterLink>
          <RouterLink to="/parent-rewards" class="nav-link" active-class="nav-link-active">🎁 奖励商店</RouterLink>
        </template>
        <template v-else-if="me.role === 'admin'">
          <RouterLink to="/admin" class="nav-link" active-class="nav-link-active">🛡️ 账号管理</RouterLink>
          <RouterLink to="/admin-stats" class="nav-link" active-class="nav-link-active">📊 系统统计</RouterLink>
        </template>
      </nav>
      <nav v-else class="main-nav">
        <RouterLink to="/login" class="nav-link" active-class="nav-link-active">🔑 登录</RouterLink>
      </nav>
    </div>
    <div class="profile-wrap" v-if="token">
      <button type="button" class="profile-btn" @click="router.push('/profile')">
        <span class="profile-name">{{ me.full_name || me.username }}</span>
        <span class="avatar">{{ avatarText }}</span>
      </button>
    </div>
  </header>
</template>

<script setup>
import { RouterLink, useRouter } from "vue-router";
import { useAppState } from "../composables/useAppState";

const router = useRouter();
const { token, me, avatarText } = useAppState();
</script>
