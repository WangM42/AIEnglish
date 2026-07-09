/**
 * 小程序运行时配置。
 *
 * 小程序不能直接请求 `localhost`，开发时请在「微信开发者工具 →
 * 详情 → 本地设置」里勾选「不校验合法域名…」，然后把下面的 API_BASE_URL
 * 指向电脑局域网或本机地址（例如 http://192.168.x.x:5001/api）。
 *
 * 部署到线上时，请改为已在公众平台配置为 request 合法域名的 https 地址。
 */
const API_BASE_URL = "http://127.0.0.1:5001/api";

module.exports = {
  API_BASE_URL,
};
