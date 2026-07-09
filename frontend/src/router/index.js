/**
 * 路由与导航守卫：未登录跳转登录页；已登录按角色限制 meta.roles；登录页带 token 时重定向到各角色首页。
 */
import { createRouter, createWebHistory } from "vue-router";
import { setToken } from "../api";
import { useAppState } from "../composables/useAppState";

const LoginView = () => import("../views/LoginView.vue");
const ParentView = () => import("../views/ParentView.vue");
const AdminView = () => import("../views/AdminView.vue");
const ChildTrainingView = () => import("../views/ChildTrainingView.vue");
const ProfileView = () => import("../views/ProfileView.vue");
const HistorySessionsView = () => import("../views/HistorySessionsView.vue");
const PronunciationView = () => import("../views/PronunciationView.vue");
const AdminStatsView = () => import("../views/AdminStatsView.vue");
const ParentTaskView = () => import("../views/ParentTaskView.vue");
const ChildTaskView = () => import("../views/ChildTaskView.vue");
const ParentRewardView = () => import("../views/ParentRewardView.vue");
const ChildRewardView = () => import("../views/ChildRewardView.vue");


export function roleHome(role) {
  if (role === "child") return "/child";
  if (role === "parent") return "/parent";
  if (role === "admin") return "/admin";
  return "/login";
}

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: "/", redirect: "/login" },
    { path: "/login", name: "login", component: LoginView, meta: { public: true } },
    { path: "/child", name: "child", component: ChildTrainingView, meta: { roles: ["child"] } },
    { path: "/parent", name: "parent", component: ParentView, meta: { roles: ["parent"] } },
    { path: "/admin", name: "admin", component: AdminView, meta: { roles: ["admin"] } },
    { path: "/admin-stats", name: "admin-stats", component: AdminStatsView, meta: { roles: ["admin"] } },
    { path: "/profile", name: "profile", component: ProfileView, meta: { roles: ["child", "parent", "admin"] } },
    { path: "/history", name: "history", component: HistorySessionsView, meta: { roles: ["child"] } },
    { path: "/pronunciation", name: "pronunciation", component: PronunciationView, meta: { roles: ["child"] } },
    { path: "/child-tasks", name: "child-tasks", component: ChildTaskView, meta: { roles: ["child"] } },
    { path: "/parent-tasks", name: "parent-tasks", component: ParentTaskView, meta: { roles: ["parent"] } },
    { path: "/parent-rewards", name: "parent-rewards", component: ParentRewardView, meta: { roles: ["parent"] } },
    { path: "/child-rewards", name: "child-rewards", component: ChildRewardView, meta: { roles: ["child"] } },
    { path: "/:pathMatch(.*)*", redirect: "/login" },
  ],
});

router.beforeEach(async (to) => {
  // 同步 token 到 axios；受保护路由需拉取 me 并校验角色
  const stored = localStorage.getItem("token");
  if (stored) {
    setToken(stored);
  }
  const { token, me, loadMe } = useAppState();
  if (stored && token.value !== stored) {
    token.value = stored;
  }

  if (to.meta.public && to.path === "/login" && stored) {
    if (!me.value?.role) await loadMe();
    if (me.value?.role) return roleHome(me.value.role);
  }

  if (to.meta.public) return true;

  if (!stored) {
    return { path: "/login", query: { redirect: to.fullPath } };
  }

  if (!me.value?.role) await loadMe();

  if (!token.value || !me.value?.role) {
    return { path: "/login", query: { redirect: to.fullPath } };
  }

  if (to.meta.roles && !to.meta.roles.includes(me.value.role)) {
    return roleHome(me.value.role);
  }

  return true;
});

export default router;
