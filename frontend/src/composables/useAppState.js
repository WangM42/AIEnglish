/**
 * 全局应用状态（单例 ref）：登录 token、当前用户、家长儿童列表、管理员用户列表与相关 CRUD。
 */
import { computed, ref } from "vue";
import {
  addChild,
  adminCreateUser,
  adminDeleteUser,
  adminUpdateUser,
  adminUsers,
  changePassword,
  deleteChild,
  formatApiError,
  forgotPassword,
  getMe,
  login,
  parentChildren,
  registerParent,
  requestRegisterCode,
  resetPassword,
  setToken,
  updateChild,
  updateMe,
} from "../api";

const token = ref(localStorage.getItem("token") || "");
const me = ref({});
const message = ref("");
const showProfileMenu = ref(false);
const showRegister = ref(false);
const showReset = ref(false);
const registerCodeDemo = ref("");
const resetTokenDemo = ref("");
const loginForm = ref({
  username: localStorage.getItem("remember_username") || "",
  password: localStorage.getItem("remember_password") || "",
  remember_me: Boolean(localStorage.getItem("remember_username")),
});
const registerForm = ref({ username: "", password: "", full_name: "", verify_target: "", verify_code: "", email: "", phone: "" });
const resetForm = ref({ username: "", token: "", new_password: "" });
const profileForm = ref({ full_name: "", email: "", phone: "" });
const passwordForm = ref({ old_password: "", new_password: "" });
const children = ref([]);
const childForm = ref({ username: "", full_name: "" });
const users = ref([]);
const adminForm = ref({ username: "", full_name: "", role: "parent", parent_id: "" });

const avatarText = computed(() => {
  const source = me.value.full_name || me.value.username || "U";
  return source.slice(0, 1).toUpperCase();
});

function defaultChildLearning() {
  return {
    english_level: "beginner",
    difficulty_tier: 1,
    manual_difficulty_lock: false,
    recent_scores: [],
    pronunciation_error_top: [],
    total_dialogue_tasks: 0,
    avg_pronunciation_score: null,
  };
}

async function _runWithMessage(fn, successMessage = "") {
  try {
    await fn();
    if (successMessage) message.value = successMessage;
  } catch (e) {
    message.value = formatApiError(e);
  }
}

async function loadChildren() {
  const data = await parentChildren();
  children.value = (data.children || []).map((c) => ({
    ...c,
    learning: { ...defaultChildLearning(), ...(c.learning || {}) },
  }));
}

async function loadUsers() {
  const data = await adminUsers();
  users.value = [...data.users].sort((a, b) => (a.id || 0) - (b.id || 0));
}

async function loadMe() {
  try {
    const data = await getMe();
    me.value = data.user;
    profileForm.value = {
      full_name: me.value.full_name || "",
      email: me.value.email || "",
      phone: me.value.phone || "",
    };
    if (me.value.role === "parent") await loadChildren();
    if (me.value.role === "admin") await loadUsers();
  } catch {
    logout();
  }
}

function logout() {
  token.value = "";
  me.value = {};
  showProfileMenu.value = false;
  setToken("");
  localStorage.removeItem("token");
}

async function doLogin() {
  const data = await login(loginForm.value);
  token.value = data.token;
  localStorage.setItem("token", token.value);
  setToken(token.value);
  if (loginForm.value.remember_me) {
    localStorage.setItem("remember_username", loginForm.value.username);
    localStorage.setItem("remember_password", loginForm.value.password);
  } else {
    localStorage.removeItem("remember_username");
    localStorage.removeItem("remember_password");
  }
  await loadMe();
  message.value = "";
}

async function doRequestCode() {
  const data = await requestRegisterCode(registerForm.value.verify_target);
  registerCodeDemo.value = data.code_for_demo;
  message.value = "验证码已生成（演示模式）";
}

async function doRegister() {
  await registerParent(registerForm.value);
  message.value = "家长注册成功，请登录";
  showRegister.value = false;
}

async function doForgotPassword() {
  const data = await forgotPassword(resetForm.value.username);
  resetTokenDemo.value = data.reset_token_for_demo || "";
  message.value = "已生成重置令牌（演示模式）";
}

async function doResetPassword() {
  await resetPassword({ token: resetForm.value.token, new_password: resetForm.value.new_password });
  message.value = "密码重置成功";
  showReset.value = false;
}

async function saveProfile() {
  await _runWithMessage(async () => {
    await updateMe(profileForm.value);
    await loadMe();
  }, "个人信息已更新");
}

async function savePassword() {
  if (!passwordForm.value.old_password || !passwordForm.value.new_password) {
    message.value = "请填写旧密码和新密码";
    return;
  }
  await _runWithMessage(async () => {
    await changePassword(passwordForm.value);
    passwordForm.value = { old_password: "", new_password: "" };
  }, "密码修改成功");
}

async function createChild() {
  await _runWithMessage(async () => {
    await addChild(childForm.value);
    await loadChildren();
  }, "儿童账号已创建");
}

async function toggleChild(child) {
  await _runWithMessage(async () => {
    await updateChild(child.id, { is_active: !child.is_active });
    await loadChildren();
  });
}

async function removeChild(childId) {
  await _runWithMessage(async () => {
    await deleteChild(childId);
    await loadChildren();
  }, "儿童账号已删除");
}

async function createUserByAdmin() {
  if (!adminForm.value.username.trim() || !adminForm.value.full_name.trim()) {
    message.value = "请填写用户名和姓名";
    return;
  }
  if (adminForm.value.role === "child" && !String(adminForm.value.parent_id || "").trim()) {
    message.value = "创建儿童账号时必须填写家长ID";
    return;
  }
  await _runWithMessage(async () => {
    await adminCreateUser({
      ...adminForm.value,
      parent_id: adminForm.value.parent_id ? Number(adminForm.value.parent_id) : null,
    });
    await loadUsers();
    resetAdminForm();
  }, "管理员创建账号成功");
}

async function toggleUser(user) {
  await _runWithMessage(async () => {
    await adminUpdateUser(user.id, { is_active: !user.is_active });
    await loadUsers();
  });
}

async function removeUser(user) {
  if (user.id === me.value.id) {
    message.value = "不能删除当前登录管理员";
    return;
  }
  await _runWithMessage(async () => {
    await adminDeleteUser(user.id);
    await loadUsers();
  }, "账号已删除");
}

function resetAdminForm() {
  adminForm.value = { username: "", full_name: "", role: "parent", parent_id: "" };
}

export function useAppState() {
  return {
    token,
    me,
    message,
    showProfileMenu,
    showRegister,
    showReset,
    registerCodeDemo,
    resetTokenDemo,
    loginForm,
    registerForm,
    resetForm,
    profileForm,
    passwordForm,
    children,
    childForm,
    users,
    adminForm,
    avatarText,
    loadMe,
    logout,
    doLogin,
    doRequestCode,
    doRegister,
    doForgotPassword,
    doResetPassword,
    saveProfile,
    savePassword,
    createChild,
    loadChildren,
    toggleChild,
    removeChild,
    createUserByAdmin,
    loadUsers,
    toggleUser,
    removeUser,
    resetAdminForm,
  };
}
