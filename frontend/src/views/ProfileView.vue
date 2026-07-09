<template>
  <section class="panel">
    <h2>个人信息</h2>
    <p class="role-badge">{{ roleLabel(me.role) }}</p>

    <div class="row">
      <label>姓名</label>
      <input v-model="profileForm.full_name" />
    </div>
    <div class="row">
      <label>邮箱</label>
      <input v-model="profileForm.email" />
    </div>
    <div class="row">
      <label>手机号</label>
      <input v-model="profileForm.phone" />
    </div>

    <div class="controls">
      <button type="button" @click="onSaveProfile">保存</button>
      <button type="button" @click="onRefreshMe">刷新</button>
      <button type="button" @click="onLogout">退出登录</button>
    </div>

    <h3>修改密码</h3>
    <div class="row">
      <label>旧密码</label>
      <input type="password" v-model="passwordForm.old_password" />
    </div>
    <div class="row">
      <label>新密码</label>
      <input type="password" v-model="passwordForm.new_password" />
    </div>
    <div class="controls">
      <button type="button" @click="onSavePassword">修改密码</button>
    </div>
  </section>
</template>

<script setup>
import { onMounted } from "vue";
import { useRouter } from "vue-router";
import { useAppState } from "../composables/useAppState";
import { roleLabel } from "../utils/labels";

const router = useRouter();

const { me, profileForm, passwordForm, saveProfile, savePassword, loadMe, logout } = useAppState();

async function onSaveProfile() {
  await saveProfile();
}

async function onSavePassword() {
  await savePassword();
}

async function onRefreshMe() {
  await loadMe();
}

function onLogout() {
  logout();
  router.push("/login");
}

onMounted(async () => {
  await loadMe();
});
</script>

