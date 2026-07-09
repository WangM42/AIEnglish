# AI 儿童英语 · 家长端微信小程序

这是家长端的微信小程序版本，复用后端 Flask API（与网页端同一套 `/api/...`），提供：

- 家长登录 / 注册 / 找回密码；
- 孩子管理（新增、启停、删除）；
- 孩子详情（英语水平 / 难度 / 每日 / 每周学习时长上限、学习汇总、趋势、日 / 周 / 月报、积分余额与流水）；
- 学习任务：发布、筛选（按孩子 / 状态）、修改、删除；
- **奖励商店**：上架物品（上传图片 / 设定所需积分 / 库存 / 指定孩子）、兑换申请审核（发放 / 拒绝退积分）；
- 个人资料：姓名 / 邮箱 / 手机、修改密码、退出登录。

> 积分规则：孩子完成任务后自动发放积分 —— **简单 +10、中等 +20、困难 +30**；
> 同一任务只发放一次（后端通过 `tasks.points_awarded` 字段防重）。

> 注：小程序环境未提供 Excel 下载按钮（`downloadParentChildExport`）；如需导出请使用网页端。

## 目录结构

```
wechat-miniprogram/
├── app.js                  # 全局入口，维护登录态
├── app.json                # 页面注册 + tabBar
├── app.wxss                # 全局样式
├── project.config.json     # 开发者工具项目配置
├── sitemap.json
├── utils/
│   ├── api.js              # wx.request 封装 + 所有后端接口
│   ├── config.js           # API_BASE_URL 集中配置
│   └── format.js           # 日期 / 文案格式化
└── pages/
    ├── login/              # 登录、注册、找回密码
    ├── home/               # 首页 Dashboard
    ├── children/           # 孩子列表 + 添加
    ├── child-detail/       # 孩子详情：设置 + 学习数据 + 报告 + 趋势
    ├── tasks/              # 任务列表 + 筛选
    ├── task-edit/          # 任务发布 / 编辑 / 删除
    ├── rewards/            # 奖励商店 + 待处理兑换
    ├── reward-edit/        # 上架 / 编辑单件奖励
    ├── redemptions/        # 全部兑换申请
    ├── profile/            # 账号资料
    └── change-password/    # 修改密码
```

## 运行步骤

1. 启动后端：
   - 在 `backend/` 目录执行 `run_backend.ps1` 或
     `python -c "from app import create_app; app=create_app(); app.run(host='0.0.0.0', port=5001)"`。
   - 确保监听地址是 `0.0.0.0`（不要只用 `127.0.0.1`），这样手机 / 模拟器才能访问。
2. 用微信开发者工具「导入项目」→ 选择 `wechat-miniprogram/` 目录。
3. 在「详情 → 本地设置」里勾选：
   - ✅ 不校验合法域名、web-view（业务域名）、TLS 版本以及 HTTPS 证书（开发期）。
4. 修改 `utils/config.js` 中的 `API_BASE_URL`：
   - 模拟器（电脑本机）：`http://127.0.0.1:5001/api`；
   - 真机调试：改成电脑在局域网中的 IP，例如 `http://192.168.1.10:5001/api`；
   - 线上部署：改为已在公众平台后台配置为 `request` 合法域名的 **https** 地址。
5. 编译运行，使用网页端已注册过的家长账号登录即可。

## 与网页端的对应关系

| 小程序页面         | 网页端对应                          | 主要接口                                           |
| ------------------ | ----------------------------------- | -------------------------------------------------- |
| `login`            | `views/LoginView.vue`               | `/auth/*`, `/me`                                   |
| `home`             | 网页端 `/parent` 首屏 + 任务速览    | `/parent/children`, `/parent/tasks`                |
| `children`         | `views/ParentView.vue` 的儿童列表   | `/parent/children` (GET / POST / PATCH / DELETE)   |
| `child-detail`     | `ParentView` 的学习数据 / 趋势 / 报告 | `/parent/children/{id}/learning-*`                 |
| `tasks` + `task-edit` | `views/ParentTaskView.vue`       | `/parent/tasks`                                    |
| `profile`          | `views/ProfileView.vue` 主要部分    | `/me`, `/auth/change-password`                     |

## 常见问题

- **`request:fail url not in domain list`**：检查是否勾选了「不校验合法域名」，或把正式域名加到公众平台白名单。
- **登录成功但立即被踢回登录页**：接口返回 401，通常是 token 过期，重新登录即可。
- **iOS 真机报 HTTPS 证书错**：开发期请勾选「不校验 TLS」；上线必须 https。
- **Excel 导出按钮在哪**：小程序暂未实现导出文件，请在网页端家长界面点击「导出 Excel」。
