<template>
  <section class="panel">
    <h2>登录</h2>
    <div class="row"><label>用户名</label><input v-model="loginForm.username" /></div>
    <div class="row"><label>密码</label><input type="password" v-model="loginForm.password" /></div>
    <div class="row">
      <label></label><input id="remember" type="checkbox" v-model="loginForm.remember_me" />
      <label for="remember">记住密码</label>
    </div>
    <div class="controls">
      <button type="button" @click="handleLogin">登录</button>
      <button type="button" @click="showRegister = !showRegister">家长注册</button>
      <button type="button" @click="showReset = !showReset">找回密码</button>
    </div>
  </section>

  <section class="panel" v-if="showRegister">
    <h2>家长注册</h2>
    <div class="row"><label>用户名</label><input v-model="registerForm.username" /></div>
    <div class="row"><label>密码</label><input type="password" v-model="registerForm.password" /></div>
    <div class="row"><label>姓名</label><input v-model="registerForm.full_name" /></div>
    <div class="row"><label>邮箱/手机号</label><input v-model="registerForm.verify_target" /></div>
    <div class="controls"><button type="button" @click="handleRequestCode">获取验证码</button></div>
    <p>测试验证码：{{ registerCodeDemo || "-" }}</p>
    <div class="row"><label>验证码</label><input v-model="registerForm.verify_code" /></div>
    <div class="row"><label>邮箱</label><input v-model="registerForm.email" /></div>
    <div class="row"><label>手机号</label><input v-model="registerForm.phone" /></div>
    <div class="controls"><button type="button" @click="handleRegister">提交注册</button></div>
  </section>

  <section class="panel" v-if="showReset">
    <h2>找回密码</h2>
    <div class="row"><label>用户名</label><input v-model="resetForm.username" /></div>
    <div class="controls"><button type="button" @click="handleForgot">申请重置</button></div>
    <p>测试重置Token：{{ resetTokenDemo || "-" }}</p>
    <div class="row"><label>重置Token</label><input v-model="resetForm.token" /></div>
    <div class="row"><label>新密码</label><input type="password" v-model="resetForm.new_password" /></div>
    <div class="controls"><button type="button" @click="handleResetPassword">提交新密码</button></div>
  </section>
</template>

<script setup>
import { useRoute, useRouter } from "vue-router";
import { formatApiError } from "../api";
import { useAppState } from "../composables/useAppState";
import { roleHome } from "../router";

const router = useRouter();
const route = useRoute();
const {
  message,
  loginForm,
  registerForm,
  resetForm,
  showRegister,
  showReset,
  registerCodeDemo,
  resetTokenDemo,
  doLogin,
  doRequestCode,
  doRegister,
  doForgotPassword,
  doResetPassword,
  me,
} = useAppState();

async function handleLogin() {
  try {
    await doLogin();
    const r = route.query.redirect;
    if (typeof r === "string" && r.startsWith("/") && !r.startsWith("//")) {
      router.push(r);
    } else {
      router.push(roleHome(me.value.role));
    }
  } catch (e) {
    message.value = formatApiError(e);
  }
}

async function handleRequestCode() {
  try {
    await doRequestCode();
  } catch (e) {
    message.value = formatApiError(e);
  }
}

async function handleRegister() {
  try {
    await doRegister();
  } catch (e) {
    message.value = formatApiError(e);
  }
}

async function handleForgot() {
  try {
    await doForgotPassword();
  } catch (e) {
    message.value = formatApiError(e);
  }
}

async function handleResetPassword() {
  try {
    await doResetPassword();
  } catch (e) {
    message.value = formatApiError(e);
  }
}
</script>
