<template>
  <section class="panel">
    <h2>账号权限维护</h2>
    <p class="tip">创建家长/儿童账号初始密码为 123，创建管理员账号初始密码为 admin123。</p>
    <div class="admin-form-grid">
      <div class="row"><label>用户名</label><input v-model="adminForm.username" placeholder="例如：parent_zhang" /></div>
      <div class="row"><label>姓名</label><input v-model="adminForm.full_name" placeholder="例如：张家长" /></div>
      <div class="row">
        <label>角色</label>
        <select v-model="adminForm.role">
          <option value="parent">家长</option>
          <option value="child">儿童</option>
          <option value="admin">管理员</option>
        </select>
      </div>
      <div class="row" v-if="adminForm.role === 'child'"><label>家长ID</label><input v-model="adminForm.parent_id" placeholder="儿童账号必填" /></div>
    </div>
    <div class="controls">
      <button type="button" @click="createUserByAdmin">创建账号</button>
      <button type="button" @click="resetAdminForm">清空表单</button>
    </div>

    <!-- 账号列表 -->
    <div class="admin-toolbar">
      <div class="row"><label>搜索</label><input v-model="adminKeyword" placeholder="按用户名/姓名搜索" /></div>
      <div class="row">
        <label>角色筛选</label>
        <select v-model="adminRoleFilter">
          <option value="all">全部</option><option value="admin">管理员</option><option value="parent">家长</option><option value="child">儿童</option>
        </select>
      </div>
      <div class="row">
        <label>状态筛选</label>
        <select v-model="adminStatusFilter">
          <option value="all">全部</option><option value="active">启用</option><option value="disabled">禁用</option>
        </select>
      </div>
      <button type="button" @click="loadUsers">刷新账号列表</button>
    </div>
    <p>共 {{ filteredUsers.length }} 个账号</p>

    <div class="user-list admin-user-list">
      <div class="user-item" v-for="(u, idx) in filteredUsers" :key="u.id">
        <div class="user-item-row">
          <div class="user-item-info">
            <strong>{{ idx + 1 }} {{ u.username }}</strong>
            <p>
              {{ u.full_name || "-" }} / {{ roleLabel(u.role) }} /
              <span :class="u.is_active ? 'badge-active' : 'badge-disabled'">{{ u.is_active ? "启用" : "禁用" }}</span>
            </p>
          </div>
          <div class="controls user-item-actions">
            <button type="button" @click="toggleUser(u)" :disabled="u.id === me.id">{{ u.is_active ? "禁用" : "启用" }}</button>
            <button type="button" @click="removeUser(u)">删除账号</button>
          </div>
        </div>
      </div>
    </div>
  </section>
</template>

<script setup>
import { computed, onMounted, ref } from "vue";
import { useAppState } from "../composables/useAppState";
import { roleLabel } from "../utils/labels";

const { users, me, adminForm, createUserByAdmin, resetAdminForm, loadUsers, toggleUser, removeUser } = useAppState();

const adminKeyword = ref("");
const adminRoleFilter = ref("all");
const adminStatusFilter = ref("all");

const filteredUsers = computed(() => {
  const keyword = adminKeyword.value.trim().toLowerCase();
  return users.value.filter((u) => {
    const roleMatch = adminRoleFilter.value === "all" || u.role === adminRoleFilter.value;
    const statusMatch = adminStatusFilter.value === "all" || (adminStatusFilter.value === "active" ? u.is_active : !u.is_active);
    const text = `${u.username || ""} ${u.full_name || ""}`.toLowerCase();
    return roleMatch && statusMatch && (!keyword || text.includes(keyword));
  });
});

onMounted(() => {
  loadUsers();
});
</script>
